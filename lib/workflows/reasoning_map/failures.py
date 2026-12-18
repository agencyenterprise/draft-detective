"""Explain the failed map step without exposing provider payloads or tracebacks."""

from lib.workflows.models import WorkflowAbortedError, WorkflowError

_STAGES = {
    "orchestrate": "Coordinating the map",
    "draft": "Drafting the map",
    "check": "An independent check",
    "publish": "The final review",
}


def map_failure(task: str | None, error_type: str | None) -> str | None:
    stage = _STAGES.get(task or "")
    if not stage or not error_type:
        return None
    if error_type.endswith("TimeoutError"):
        return f"{stage} failed because the model request timed out."
    if error_type.endswith("RateLimitError"):
        return f"{stage} failed because the model provider's rate limit was reached."
    if error_type.endswith("APIConnectionError"):
        return f"{stage} failed because the model provider could not be reached."
    return f"{stage} failed ({error_type})."


def abort_map(errors: list[WorkflowError], fallback: str) -> WorkflowAbortedError:
    # The node decorator recorded the underlying exception before the graph
    # noticed a missing output. Keep that cause in the run's failure message.
    for error in errors:
        if error.details and (
            reason := map_failure(error.task_name, error.details.error_type)
        ):
            return WorkflowAbortedError(reason)
    return WorkflowAbortedError(fallback)
