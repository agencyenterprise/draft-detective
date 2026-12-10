"""The token usage of every model call in a thread, subagents' calls included.

A thread's messages hold only the orchestrator's model calls: a subagent runs its
own graph, and only its final reply reaches the parent. So the usage of each call
is recorded in a state key of its own, ``llm_usage``, keyed by the call's message
id. deepagents returns the keys a subagent changed to its parent, so a subagent
running this middleware carries its own calls back up.

The key is kept small in the checkpoints, which store a new version of a channel
at every step. It is a delta channel, so a step stores only the records it adds
rather than the whole dict again (the messages use the same). And it is left out
of a subagent's input, so a subagent starts with no records and hands back only
its own, rather than a copy of the parent's.

``thread_cost`` prices what was recorded with the same pricing as workflow runs.
A thread begun before calls were recorded has no cost, rather than the cost of its
recent turns: its first orchestrator call that reported usage has no record.
"""

from collections.abc import Sequence
from typing import Annotated, Any, NotRequired
from uuid import uuid4

from langchain.agents.middleware import AgentMiddleware, AgentState
from langchain.agents.middleware.types import OmitFromInput
from langchain_core.messages import AIMessage
from langgraph.channels.delta import DeltaChannel
from langgraph.runtime import Runtime

from lib.services.workflow_runs.cost.breakdown import CostBreakdown, UsageRecord
from lib.services.workflow_runs.cost.extractor import usage_record
from lib.services.workflow_runs.cost.pricing import compute_cost

LLM_USAGE_KEY = "llm_usage"


Records = dict[str, dict[str, Any]]


def merge_usage(held: Records | None, updates: Sequence[Records | None]) -> Records:
    """The records held and those of each update, one per model call.

    Records are only ever added, keyed by message id, so merging a batch of
    updates at once gives the same as merging them one by one, as a delta
    channel requires.
    """

    merged = dict(held or {})
    for update in updates:
        merged.update(update or {})
    return merged


class UsageState(AgentState[Any]):
    # OmitFromInput must come before the channel, or langgraph loses the reducer.
    llm_usage: NotRequired[
        Annotated[
            Records, OmitFromInput, DeltaChannel(merge_usage, snapshot_frequency=50)
        ]
    ]


def usage_update(state: dict[str, Any]) -> dict[str, Any] | None:
    """The state update recording the last model call's usage, if it reported any."""

    messages = state.get("messages") or []
    last = messages[-1] if messages else None
    if not isinstance(last, AIMessage):
        return None
    record = usage_record(last)
    if record is None:
        return None
    return {
        LLM_USAGE_KEY: {last.id or str(uuid4()): record.model_dump(exclude_none=True)}
    }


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
    """The cost of every model call recorded in a thread; None when it recorded
    none, or when it began before calls were recorded."""

    usage = values.get(LLM_USAGE_KEY) or {}
    if not usage or _has_unrecorded_calls(values.get("messages") or [], usage):
        return None
    return compute_cost([UsageRecord.model_validate(r) for r in usage.values()])


def _has_unrecorded_calls(messages: list[Any], usage: dict[str, Any]) -> bool:
    """Whether the thread's first orchestrator call that reported usage has no
    record: a thread begun before calls were recorded.

    Only the first call decides. A later call can lose its record when a turn
    stops between the model's step and the one that records it (a cancel, a
    restart); that call goes uncounted, but the rest of the cost still shows.
    """

    first = next(
        (m for m in messages if isinstance(m, AIMessage) and usage_record(m)), None
    )
    return first is not None and first.id not in usage
