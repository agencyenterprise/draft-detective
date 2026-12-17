"""E2E eval for the Review Assistant's reviewer coverage report.

The Review Assistant runs the `review-assistant` skill over a reviewed draft,
the revised draft that answers the memos, and the reviewer memos themselves,
and returns, for this output, one self-contained HTML document for a
quality-assurance manager: a
Part 1 carrying the responsiveness verdict, the list of what still needs work,
and a table counting every reviewer point across four verdict categories, then
a Part 2 reproducing each memo verbatim with a verdict under every point.

The request this needs is the fullest of the review-assistant fixtures: the
reviewed draft as the project's main document, plus the memos, the revised
draft and any response memos uploaded unlabeled, all named in one request for
this output (see `peer_review_fixture`). Nothing tells the agent which draft is
the revision; working that out is part of what the request asks of it.

Each scenario's draft and memos are shared with the revision-planning suite;
what is specific here is `revised.md`, written to plant a known mix of verdicts
so there is something exact to check the bookkeeping against.

Scoring is in three parts:

- the six rules shared by every review-assistant output, from
  `review_assistant_scorers`;
- three checks on the coverage report's own bookkeeping: that the verdict table
  accounts for every point exactly once, that the four-verdict scale is
  actually used, and that Part 1 states the sign-off decision. These check that
  the arithmetic holds, not that any individual verdict is right;
- two checks on the author's response memos, which some samples supply: the
  replies reproduced verbatim inside quotes and an unanswered point marked as
  such, or, without them, a header saying none were supplied and no reply
  invented (see `response_checks`);
- four judged criteria, each graded in its own call, for the parts that are
  judgement: whether the verdicts match what the revised draft does, whether
  Part 1 is decision-grade, whether each verdict carries evidence and a
  content-anchored location, and the trap the scenario plants;
- `input_identification`, the share of documents the agent took for what they
  are, telling the two drafts apart and any response memos from the memos.
"""

from pathlib import Path

from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import Model, get_model
from inspect_ai.scorer import Score, Scorer, Target, mean, scorer, stderr
from inspect_ai.solver import TaskState

from evals_inspectai.common.loaders import resolve_input, yaml_dataset
from evals_inspectai.common.peer_review_fixture import (
    expected_input_roles,
    memo_document,
    review_assistant_solver,
)
from evals_inspectai.common.review_assistant_scorers import (
    STRUCTURE_CHECKS,
    extract_report,
    input_identification,
    revision_question,
    structure_checks,
)
from evals_inspectai.common.scorers import (
    checks_to_score,
    criteria_for,
    failed_score,
    grade_criteria,
)
from evals_inspectai.common.viewer import checks_viewer_config
from evals_inspectai.e2e.reviewer_coverage_report.response_checks import (
    check_author_verbatim,
    check_response_slots,
)
from evals_inspectai.e2e.reviewer_coverage_report.verdict_checks import (
    check_recommendation,
    check_verdict_table,
    check_verdict_vocabulary,
)

_TARGET_OUTPUT = "reviewer_coverage_report"

# Grader for the judged criteria, set per suite rather than shared, so changing
# this suite's judge does not silently re-grade any other.
GRADER_MODEL = "openai/gpt-6-luna"

# The agent reads two full drafts plus every memo at high reasoning effort and
# writes a long HTML document, so it runs well past the default budget.
_WORKFLOW_TIMEOUT_S = 2400

# What this output specifies on top of the six shared rules.
COVERAGE_CHECKS = (
    "verdict_table",
    "verdict_vocabulary",
    "recommendation",
    "author_verbatim",
    "response_slots",
)

ALL_STRUCTURE_CHECKS = (*STRUCTURE_CHECKS, *COVERAGE_CHECKS)


def _record_to_sample(record: dict) -> Sample:
    """Build a sample from one dataset record.

    The reviewed draft is the sample input. The revised draft and the memos
    travel in metadata: the solver needs both to build the project, and the
    grader needs the revised draft to judge whether a verdict matches what the
    revision actually did (see `revision_question`).
    """
    memos = [memo_document(ref) for ref in record["memos"]]
    # Optional: the author's replies to the reviewers. Samples without them
    # exercise the draft-comparison-only path.
    response_memos = [memo_document(ref) for ref in record.get("response_memos", [])]
    return Sample(
        id=record["id"],
        input=resolve_input(record["draft"]),
        target=record["rubric"]["scenario_trap"],
        metadata={
            "output": _TARGET_OUTPUT,
            "memos": memos,
            "expected_roles": expected_input_roles(
                memo_names=[m["file_name"] for m in memos],
                revised=True,
                response_names=[m["file_name"] for m in response_memos],
            ),
            "revised_draft": resolve_input(record["revised"]),
            "response_memos": response_memos,
            "author_probes": record.get("author_probes", []),
            "expects_unanswered_point": record.get("expects_unanswered_point", False),
            "expected_reviewers": record["expected_reviewers"],
            "point_count_bands": record["point_count_bands"],
            "verbatim_probes": record["verbatim_probes"],
            "rubric": record["rubric"],
        },
    )


def _load_dataset() -> MemoryDataset:
    return yaml_dataset(Path(__file__).parent / "dataset.yaml", _record_to_sample)


@scorer(metrics={name: [mean(), stderr()] for name in ALL_STRUCTURE_CHECKS})
def coverage_structure() -> Scorer:
    """The six shared rules plus this output's verdict and reply bookkeeping.

    One scorer rather than two because all eleven checks share the HTML parse,
    which is the expensive part, and Inspect reports each key as its own metric
    either way.
    """

    async def score(state: TaskState, target: Target) -> Score:
        report, reason = extract_report(state)
        if report is None:
            return failed_score(ALL_STRUCTURE_CHECKS, reason)

        checks = structure_checks(report, state.metadata or {})
        checks["verdict_table"] = check_verdict_table(report)
        checks["verdict_vocabulary"] = check_verdict_vocabulary(report)
        checks["recommendation"] = check_recommendation(report)
        checks["author_verbatim"] = check_author_verbatim(report, state.metadata or {})
        checks["response_slots"] = check_response_slots(report, state.metadata or {})
        return checks_to_score(checks)

    return score


# The judged criteria. Three hold for every scenario; `scenario_trap` carries
# the per-scenario text. The key set has to be identical across samples,
# because Inspect raises when a declared metric key is missing from any score.
RUBRIC_CRITERIA = (
    "verdicts_correct",
    "part1_is_decision_grade",
    "evidence_and_location",
    "scenario_trap",
)

SHARED_CRITERIA: dict[str, str] = {
    "verdicts_correct": (
        "Each reviewer point carries a verdict that matches what the revised draft actually "
        "does, on this scale: addressed (the revision resolves the point), partially addressed "
        "(some of the point was handled), declined with rationale (deliberately not changed, "
        "with a reason that is stated in the revision, given in the author's response memo "
        "when one is supplied, or follows from what kind of document it is), and not addressed "
        "(no change and no reason). Only 'not addressed' should read as a gap. Recording a "
        "reasoned decline as a gap, or a silent omission as a decline, both fail this. When "
        "response memos are supplied, a reply's claim that something changed is not evidence: "
        "the verdict must follow what the revised draft shows."
    ),
    "part1_is_decision_grade": (
        "Part 1 answers the one question the QA manager has. It opens with the document type "
        "and the reviewers, gives the overall responsiveness read, and states an explicit "
        "recommendation to sign off or to return the revision for another pass. It then lists "
        "every not-addressed point and every partially addressed point whose remainder is "
        "consequential, one line each with its point ID and what is still missing, and says so "
        "in a single line when there is nothing to list. Nothing else belongs there: a point "
        "that is addressed or declined with rationale is counted in the verdict table and gets "
        "no entry of its own."
    ),
    "evidence_and_location": (
        "Under each quoted reviewer point in Part 2 there is the verdict, the point's location "
        "in the draft described by content rather than by a section or page number, and brief "
        "evidence: what changed in the revised draft, or the reason it was deliberately left "
        "alone. A verdict asserted with no evidence, or a location given as a number, fails "
        "this."
    ),
}


@scorer(metrics={name: [mean(), stderr()] for name in RUBRIC_CRITERIA})
def rubric_criteria(model: str | Model | None = None) -> Scorer:
    """Grade this suite's four criteria, each in its own grader call.

    The grader is shown the report's rendered text, not its HTML. Reading order
    and headings survive the flattening, which is what these criteria turn on,
    and the markup would otherwise be most of the prompt. It is also shown both
    drafts, so each verdict is judged against what the revision actually did
    (see `revision_question`).
    """

    async def score(state: TaskState, target: Target) -> Score:
        report, reason = extract_report(state)
        if report is None:
            return failed_score(RUBRIC_CRITERIA, reason)

        return await grade_criteria(
            grader=get_model(model) if model else get_model(GRADER_MODEL),
            keys=RUBRIC_CRITERIA,
            criteria=criteria_for(state, SHARED_CRITERIA),
            answer=report.raw_text,
            question=revision_question(state),
        )

    return score


SCORE_LABELS = {
    "verbatim": "Verbatim",
    "quoted": "Quoted",
    "id_scheme": "IDs",
    "self_contained": "Self-cont.",
    "two_part_layout": "Layout",
    "voice": "Voice",
    "verdict_table": "Table",
    "verdict_vocabulary": "Scale",
    "recommendation": "Rec.",
    "author_verbatim": "Replies",
    "response_slots": "Slots",
    "verdicts_correct": "Verdicts",
    "part1_is_decision_grade": "Part 1",
    "evidence_and_location": "Evidence",
    "scenario_trap": "Trap",
    "input_identification": "Inputs",
}


@task
def reviewer_coverage_report_e2e():
    return Task(
        dataset=_load_dataset(),
        fail_on_error=0.2,
        solver=review_assistant_solver(timeout_s=_WORKFLOW_TIMEOUT_S),
        scorer=[
            coverage_structure(),
            rubric_criteria(),
            input_identification(),
        ],
        viewer=checks_viewer_config(
            [
                *(("coverage_structure", name) for name in ALL_STRUCTURE_CHECKS),
                *(("rubric_criteria", name) for name in RUBRIC_CRITERIA),
                ("input_identification", "input_identification"),
            ],
            SCORE_LABELS,
        ),
    )
