"""Match each decision to a specific numbered finding in a specific check."""

import re

from lib.workflows.models import WorkflowAbortedError

_HEADER = re.compile(r"(map|[CR]\d+):\s*(no|\d+) findings?\.?", re.I)
_DECISION = re.compile(
    r"(map|[CR]\d+)#(\d+):\s*(accepted|rejected)\b\s*[-—:]?\s*\S.*", re.I
)


def finding_ids(target: str, text: str) -> list[str]:
    plain = text.replace("**", "").strip()
    header = _HEADER.fullmatch(plain.split("\n")[0].strip())
    if not header or header[1].lower() != target.lower():
        raise WorkflowAbortedError(f"Missing or incomplete check for {target}.")
    count = 0 if header[2].lower() == "no" else int(header[2])
    numbers = re.findall(r"^[ \t]*(\d+)[.)][ \t]+\S", plain, re.M)
    if count > 10 or numbers != [str(n) for n in range(1, count + 1)]:
        raise WorkflowAbortedError(f"Missing numbered findings for {target}.")
    return [f"{target}#{n}" for n in numbers]


def review_instructions(findings: dict[str, str]) -> str:
    ids = [
        key for target, text in findings.items() for key in finding_ids(target, text)
    ]
    return (
        "Follow 'Check the map'. Read every file under /map-checks/. Decide each finding, "
        "revise /reasoning-map.json once if needed and validate it. Write /map-checks/decisions.md. "
        "For each finding write a separate line like 'C1#2: accepted — reason' or "
        "'map#1: rejected — reason'. Use exactly these finding IDs: "
        + (", ".join(ids) or "none. Write 'No findings.'")
        + ". Reply with the counts and key decisions."
    )


def verify_decisions(findings: dict[str, str], decisions: str) -> None:
    expected = [
        key.lower()
        for target, text in findings.items()
        for key in finding_ids(target, text)
    ]
    decided = []
    for line in decisions.replace("**", "").splitlines():
        match = _DECISION.fullmatch(line.strip().removeprefix("- "))
        if match:
            decided.append(f"{match[1].lower()}#{match[2]}")
    if sorted(expected) != sorted(decided):
        raise WorkflowAbortedError(
            "The review did not decide each finding exactly once."
        )
