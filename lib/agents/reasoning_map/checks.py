"""What code checks in a reasoning map before anyone reads it.

The map's shape (ids, links, layers) and its anchors are facts code can settle, so
the mapper hears about them at once and the map's checkers can spend their effort
on what only reading can judge. ``check_map`` returns every problem it finds, each a
sentence that names the item and says what to fix.
"""

import json
import re
from collections.abc import Callable

from pydantic import ValidationError

from lib.agents.reasoning_map.anchors import locate, normalize, unquoted_fragments
from lib.agents.reasoning_map.schema import Claim, DataSource, Fact, Lines, ReasoningMap

# Enough to fix in one pass; the rest come back on the next check.
MAX_PROBLEMS = 40

# Where an attached report lives: the map's anchors are checked against nothing else.
REPORTS_DIR = "/attachments/"

# An id as the page parses it: a layer's letter and ASCII digits.
_ID = re.compile(r"[RCFD][0-9]+")


def parse_map(text: str) -> tuple[ReasoningMap | None, list[str]]:
    """The map in a ``reasoning-map.json``, or why it isn't one."""

    try:
        raw = json.loads(text)
    except json.JSONDecodeError as error:
        return None, [f"The file is not valid JSON: {error}."]
    try:
        return ReasoningMap.model_validate(raw), []
    except ValidationError as error:
        return None, [
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}." for e in error.errors()
        ]


def check_map(reasoning_map: ReasoningMap, report: str | None) -> list[str]:
    """Every problem with the map's ids, links and anchors; empty when it is sound.
    Fills in each anchored item's ``lines`` as a side effect."""

    problems = _ids(reasoning_map)
    problems += _links(reasoning_map)
    if not reasoning_map.report.startswith(REPORTS_DIR):
        problems.append(
            f"report: {reasoning_map.report!r} isn't an attached report. Give the path "
            f"under {REPORTS_DIR} you were given."
        )
    elif report is None:
        problems.append(f"The report {reasoning_map.report!r} isn't among the files.")
    else:
        problems += _anchors(reasoning_map, report)
    return problems


def _ids(m: ReasoningMap) -> list[str]:
    problems, seen = [], set()
    for prefix, layer in m.layers().items():
        for item in layer:
            if not (item.id.startswith(prefix) and _ID.fullmatch(item.id)):
                problems.append(
                    f"{item.id}: an id here is {prefix} and a number ({prefix}1, {prefix}2…)."
                )
            if item.id in seen:
                problems.append(f"{item.id}: used for more than one item.")
            seen.add(item.id)
    return problems


def _links(m: ReasoningMap) -> list[str]:
    ids = {prefix: {i.id for i in layer} for prefix, layer in m.layers().items()}
    used: set[str] = set()
    problems: list[str] = []

    def follow(source: str, targets: list[str], prefix: str, what: str) -> None:
        for target in targets:
            used.add(target)
            if target not in ids[prefix]:
                problems.append(
                    f"{source}: {what} {target}, which isn't a {_KIND[prefix]} of the map."
                )

    for r in m.recommendations:
        follow(r.id, r.rests_on, "C", "rests on")
    for c in m.claims:
        follow(c.id, c.rests_on, "F", "rests on")
    for f in m.facts:
        problems += _fact_source(f)
        if f.derived:
            follow(f.id, f.derived.data, "D", "is derived from")
    for item in [*m.claims, *m.recommendations]:
        problems += _because(item)
    for prefix in "FD":
        for unused in sorted(ids[prefix] - used, key=_order):
            problems.append(
                f"{unused}: nothing rests on it. Link it, or leave it out of the map."
            )
    return problems


def _fact_source(f: Fact) -> list[str]:
    cited = bool(f.cited and f.cited.strip())
    if (f.derived is None) == (not cited):
        return [
            f"{f.id}: say where it comes from, either derived (method and data) or cited, not both."
        ]
    return []


def _because(item: Claim) -> list[str]:
    if item.because.basis == "stated" and not item.because.where:
        return [f'{item.id}: a stated "because" says where the report states it.']
    return []


def _anchors(m: ReasoningMap, report: str) -> list[str]:
    norm, problems = normalize(report), []
    for item in m.items():
        # Only lines code finds survive: a model-written value, or one left from an
        # anchor since removed, would be shown and ordered by.
        item.lines = None
        anchor = getattr(item, "anchor", None)
        if not anchor:
            continue
        found = locate(anchor, report, norm, getattr(item, "section", None))
        if found is None:
            problems.append(
                f"{item.id}: its anchor isn't in the report. Copy the report's words exactly: "
                f"{_short(anchor)!r}"
            )
            continue
        item.lines = Lines(start=found.start, end=found.end)
        item.set_offset(found.offset)
        # A table's figures are reported in a sentence of the mapper's own, under the
        # table's title; every other item quotes its anchor.
        if not isinstance(item, DataSource) and not getattr(item, "from_table", False):
            for missing in unquoted_fragments(item.text, anchor):
                problems.append(
                    f"{item.id}: its text says {_short(missing)!r}, which its anchor doesn't. "
                    "Quote the anchor, with your own words only in [brackets]."
                )
    return problems


_KIND = {"R": "recommendation", "C": "claim", "F": "fact", "D": "data source"}


def _order(item_id: str) -> int:
    return int(item_id[1:]) if _ID.fullmatch(item_id) else 0


def _short(text: str, limit: int = 120) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def summary(problems: list[str], describe: Callable[[], str]) -> str:
    """What the mapper reads back: the problems to fix, or that the map is sound."""

    if not problems:
        return describe()
    shown = problems[:MAX_PROBLEMS]
    more = len(problems) - len(shown)
    lines = "\n".join(f"- {p}" for p in shown)
    tail = f"\n…and {more} more; check again after fixing these." if more else ""
    return f"The map has {len(problems)} problem(s) to fix in reasoning-map.json:\n{lines}{tail}"
