"""E2E eval for the Reference Downloader workflow.

Declared by ``skills/reference-download/SKILL.md``. For each reference the
workflow searches the web for the full original content, downloads a
candidate, verifies it, and concludes found, found but not accessible, or not
found; a found file is kept in the project as a supporting document, and every
other download is cleaned up.

Ground truth is ``dataset.yaml``: references of many kinds (reports,
articles, preprints, testimony, doctrine, a public law, press releases, a
database, a homepage, a social post, a paywalled forecast, fabricated
references), each with the conclusions a correct run may reach, phrases from
the work's title and phrases from its last part (see ``records``).

The solver runs the workflow the way the app does (upload the document, run
document processing and reference extraction, start the downloader for the
reference) and then reads the project's files back through the app's file
listing. It checks each file's text for the record's phrases there and keeps
only the verdicts, so ``download_checks`` scores the file the app kept, not
the agent's account of it, and the log holds no downloaded text of its own.
The agent's replayed conversation does carry what its ``read_file_content``
tool returned, as it always has.
"""

import json
from pathlib import Path

from inspect_ai import Task, task
from inspect_ai.model import ModelOutput
from inspect_ai.scorer import Score, Scorer, Target, scorer
from inspect_ai.solver import Generate, Solver, TaskState, solver

from evals_inspectai.common.api_client import (
    create_project_and_start_workflows,
    get_project_files,
    poll_workflow_run_until_complete,
    start_workflow,
)
from evals_inspectai.common.api_solver import surface_conversations
from evals_inspectai.common.errors import WorkflowCompletionError
from evals_inspectai.common.issue_checks import PER_KEY_METRICS
from evals_inspectai.common.model_override import output_model_name
from evals_inspectai.common.viewer import checks_viewer_config
from evals_inspectai.e2e.reference_downloader.records import (
    DESCRIPTIONS,
    KEYS,
    DownloaderOutput,
    DownloadRecord,
    download_dataset,
    download_scores,
    load_records,
    text_checks,
)

DATASET = Path(__file__).parent / "dataset.yaml"

SCORE_LABELS = {
    "conclusion_accepted": "Conclusion",
    "file_kept_when_found": "File kept",
    "file_matches_reference": "File matches",
    "file_complete": "Complete",
    "no_file_when_not_found": "No stray file",
    "reason_when_inaccessible": "Reason",
    "url_when_found": "URL",
}


def project_file_summary(record: DownloadRecord, listed: dict) -> dict:
    """One file from the app's listing, reduced to its verdicts: the text is checked here
    and dropped, so it never reaches the log."""
    markdown = listed.get("markdown") or ""
    title_found, end_found = text_checks(record, markdown)
    return {
        "id": str(listed.get("id")),
        "role": listed.get("role") or "",
        "file_name": listed.get("file_name") or "",
        "chars": len(markdown),
        "title_found": title_found,
        "end_found": end_found,
    }


@solver
def reference_downloader_solver(
    timeout_s: float = 600, poll_interval_s: float = 5
) -> Solver:
    """Run the reference_downloader workflow via the API for one reference, then read the
    project's files back through the app's file listing and check them against the record.
    A solver rather than an agent, since the checks need the sample's record."""

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        reference = state.input_text
        record = DownloadRecord.model_validate(state.metadata["record"])
        project_id = await create_project_and_start_workflows(
            file_content=f"## References\n\n{reference}",
            file_name="eval-document.md",
            workflow_types=["document_processing", "reference_extraction"],
        )
        workflow_run_id = await start_workflow(
            {
                "type": "reference_downloader",
                "project_id": project_id,
                "references": [{"reference_id": "ref-1", "text": reference}],
            }
        )
        try:
            run_detail = await poll_workflow_run_until_complete(
                workflow_run_id, timeout_s=timeout_s, interval_s=poll_interval_s
            )
        except TimeoutError as e:
            raise WorkflowCompletionError(str(e)) from e

        workflow_state = run_detail.get("state") or {}
        _check_item_errors(workflow_state)
        workflow_state["project_files"] = [
            project_file_summary(record, f) for f in await get_project_files(project_id)
        ]
        await surface_conversations(
            state,
            workflow_state,
            "reference_downloader",
            item_messages_key="fetched_references",
            item_label="reference",
        )
        state.output = ModelOutput(
            completion=json.dumps(workflow_state), model=output_model_name(run_detail)
        )
        return state

    return solve


def _check_item_errors(workflow_state: dict) -> None:
    """Raise if any fetched reference has a per-item error."""
    for item in workflow_state.get("fetched_references", []):
        if isinstance(item, dict) and item.get("error"):
            raise WorkflowCompletionError(
                f"Reference '{item.get('input_reference', '?')}' failed: {item['error']}"
            )


@scorer(metrics=PER_KEY_METRICS)
def download_checks() -> Scorer:
    """The conclusion and the file the app kept, one key per check (see ``records.download_scores``)."""

    async def score(state: TaskState, target: Target) -> Score:
        try:
            output = DownloaderOutput.model_validate_json(state.output.completion)
        except ValueError as e:
            return Score(
                value=dict.fromkeys(KEYS, 0.0),
                explanation=f"could not parse the workflow state: {e}",
            )
        item = (
            output.fetched_references[0].result if output.fetched_references else None
        )
        if item is None:
            return Score(value=dict.fromkeys(KEYS, 0.0), explanation="no fetch result")
        record = DownloadRecord.model_validate(state.metadata["record"])
        values, explanation = download_scores(item, output.project_files, record)
        return Score(value=values, explanation=explanation)

    return score


@task
def reference_downloader_e2e(timeout_s: float = 600) -> Task:
    """Run Reference Downloader on every reference and check the conclusion and the kept file.

    Args:
        timeout_s: How long to wait for one workflow run through the API.
    """
    records = load_records(DATASET)
    return Task(
        dataset=download_dataset(records, DATASET),
        metadata={
            "ground_truth": (
                "One reference per record, with the conclusions a correct run may reach, phrases of the work's title "
                "and phrases of its last part, checked against the file the app kept. A NaN metric value means the "
                "conclusion, or a record without such phrases, made that check moot."
            ),
            "metrics": {"download_checks": DESCRIPTIONS},
        },
        solver=reference_downloader_solver(timeout_s=timeout_s),
        scorer=download_checks(),
        fail_on_error=0.2,
        viewer=checks_viewer_config(
            [("download_checks", k) for k in KEYS], SCORE_LABELS
        ),
    )
