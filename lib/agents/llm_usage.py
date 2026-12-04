"""The token usage of every model call in a thread, subagents' calls included.

A thread's messages hold only the orchestrator's model calls: a subagent runs its
own graph, and only its final reply reaches the parent. So the usage of each call
is recorded in a state key of its own, ``llm_usage``, keyed by the call's message
id. deepagents hands a subagent the parent's state and returns the keys the
subagent changed, so a subagent running this middleware carries its own calls back
up. Merging by id keeps a record counted once, though every subagent also returns
the parent's records it was handed.

``thread_cost`` prices what was recorded with the same pricing as workflow runs.
A thread whose history began before calls were recorded has no cost, rather than
the cost of its recent turns: its orchestrator's messages show calls with usage
and no record.
"""

from typing import Annotated, Any, NotRequired
from uuid import uuid4

from langchain.agents.middleware import AgentMiddleware, AgentState
from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from lib.services.workflow_runs.cost.breakdown import CostBreakdown, UsageRecord
from lib.services.workflow_runs.cost.extractor import usage_record
from lib.services.workflow_runs.cost.pricing import compute_cost

LLM_USAGE_KEY = "llm_usage"


def merge_usage(
    held: dict[str, dict[str, Any]] | None, update: dict[str, dict[str, Any]] | None
) -> dict[str, dict[str, Any]]:
    """The records of both, one per model call."""

    return {**(held or {}), **(update or {})}


class UsageState(AgentState[Any]):
    llm_usage: NotRequired[Annotated[dict[str, dict[str, Any]], merge_usage]]


def usage_update(state: dict[str, Any]) -> dict[str, Any] | None:
    """The state update recording the last model call's usage, if it reported any."""

    messages = state.get("messages") or []
    last = messages[-1] if messages else None
    if not isinstance(last, AIMessage):
        return None
    record = usage_record(last)
    if record is None:
        return None
    return {LLM_USAGE_KEY: {last.id or str(uuid4()): record.model_dump()}}


class LlmUsageMiddleware(AgentMiddleware[Any, Any, Any]):
    """Records each model call's token usage in the agent's state."""

    state_schema = UsageState

    def after_model(self, state: Any, runtime: Runtime[Any]) -> dict[str, Any] | None:
        return usage_update(dict(state))

    async def aafter_model(
        self, state: Any, runtime: Runtime[Any]
    ) -> dict[str, Any] | None:
        return usage_update(dict(state))


def thread_cost(values: dict[str, Any]) -> CostBreakdown | None:
    """The cost of every model call in a thread; None when it recorded none, or when
    some of its calls went unrecorded (a thread from before calls were recorded)."""

    usage = values.get(LLM_USAGE_KEY) or {}
    if not usage or _has_unrecorded_calls(values.get("messages") or [], usage):
        return None
    return compute_cost([UsageRecord.model_validate(r) for r in usage.values()])


def _has_unrecorded_calls(messages: list[Any], usage: dict[str, Any]) -> bool:
    """Whether an orchestrator call that reported usage has no record of it."""

    return any(
        isinstance(m, AIMessage) and usage_record(m) is not None and m.id not in usage
        for m in messages
    )
