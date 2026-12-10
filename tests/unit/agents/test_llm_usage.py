"""Recording every model call's usage, subagents' included, and pricing it."""

from typing import Any

import pytest
from deepagents.middleware.subagents import SubAgent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from lib.agents.deep_agent_setup import agent_input, build_deep_agent
from lib.agents.llm_usage import (
    LLM_USAGE_KEY,
    LlmUsageMiddleware,
    UsageState,
    merge_usage,
    thread_cost,
    usage_update,
)

MODEL = "gpt-6.1-terra"


class FakeModel(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeModel":
        return self


class HandedRecords(AgentMiddleware[Any, Any, Any]):
    """Notes which usage records a subagent was handed when it started."""

    state_schema = UsageState

    def __init__(self, seen: list[set[str]]) -> None:
        super().__init__()
        self.seen = seen

    def before_agent(self, state: Any, runtime: Any) -> None:
        self.seen.append(set(state.get(LLM_USAGE_KEY) or {}))

    async def abefore_agent(self, state: Any, runtime: Any) -> None:
        self.before_agent(state, runtime)


def _call(
    id: str, content: str = "", tool_calls: list[dict[str, Any]] | None = None
) -> AIMessage:
    return AIMessage(
        content=content,
        id=id,
        tool_calls=tool_calls or [],
        response_metadata={"model": MODEL},
        usage_metadata={
            "input_tokens": 1000,
            "output_tokens": 100,
            "total_tokens": 1100,
        },
    )


def test_the_last_model_call_is_recorded_under_its_message_id() -> None:
    update = usage_update({"messages": [HumanMessage("go"), _call("resp_1")]})
    assert update == {
        LLM_USAGE_KEY: {
            "resp_1": {
                "model_name": MODEL,
                "input_tokens": 1000,
                "output_tokens": 100,
                "cache_read_tokens": 0,
                "cache_write_tokens": 0,
                "cache_write_1h_tokens": 0,
            }
        }
    }


def test_nothing_is_recorded_without_a_model_call_that_reports_usage() -> None:
    assert usage_update({"messages": []}) is None
    assert usage_update({"messages": [ToolMessage("x", tool_call_id="c")]}) is None
    assert usage_update({"messages": [AIMessage("no usage", id="r")]}) is None


def test_merging_a_batch_of_records_equals_merging_them_one_by_one() -> None:
    held = {"p1": {"n": 1}}
    first, second = {"s1": {"n": 2}}, {"s2": {"n": 3}, "p1": {"n": 1}}
    assert merge_usage(merge_usage(held, [first]), [second]) == merge_usage(
        held, [first, second]
    )
    assert set(merge_usage(held, [first, second])) == {"p1", "s1", "s2"}


def test_a_thread_that_recorded_nothing_has_no_cost() -> None:
    assert thread_cost({}) is None


def test_a_thread_whose_every_call_was_recorded_is_priced() -> None:
    calls = [_call("resp_1"), _call("resp_2")]
    values: dict[str, Any] = {"messages": [HumanMessage("go"), *calls]}
    for call in calls:
        update = usage_update({"messages": [call]}) or {}
        values = {
            **values,
            LLM_USAGE_KEY: merge_usage(
                values.get(LLM_USAGE_KEY), [update[LLM_USAGE_KEY]]
            ),
        }
    cost = thread_cost(values)
    assert cost is not None
    assert cost.request_count == 2


def test_a_thread_begun_before_calls_were_recorded_has_no_cost() -> None:
    # An older report continued later: its first call has usage but no record.
    old, new = _call("resp_old"), _call("resp_new")
    values = {
        "messages": [HumanMessage("go"), old, HumanMessage("again"), new],
        **(usage_update({"messages": [new]}) or {}),
    }
    assert thread_cost(values) is None


def test_a_later_call_that_lost_its_record_leaves_the_rest_of_the_cost() -> None:
    # A turn stopped between the model's step and the one that records it.
    first, lost, last = _call("resp_1"), _call("resp_lost"), _call("resp_3")
    records = {
        **(usage_update({"messages": [first]}) or {})[LLM_USAGE_KEY],
        **(usage_update({"messages": [last]}) or {})[LLM_USAGE_KEY],
    }
    values = {
        "messages": [HumanMessage("go"), first, lost, last],
        LLM_USAGE_KEY: records,
    }
    cost = thread_cost(values)
    assert cost is not None
    assert cost.request_count == 2


@pytest.mark.asyncio
async def test_parallel_subagents_carry_their_calls_back_to_the_thread() -> None:
    calls = [
        {"name": "task", "args": {"description": d, "subagent_type": d}, "id": f"c{d}"}
        for d in ("first", "second")
    ]
    parent = FakeModel(
        messages=iter([_call("p1", tool_calls=calls), _call("p2", "ok")])
    )
    handed: list[set[str]] = []
    subagents: list[SubAgent] = [
        {
            "name": name,
            "description": name,
            "system_prompt": "Reply.",
            "model": FakeModel(messages=iter([_call(f"s-{name}", "done")])),
            "tools": [],
            "middleware": [HandedRecords(handed), LlmUsageMiddleware()],
        }
        for name in ("first", "second")
    ]
    agent = build_deep_agent(
        model=parent,
        subagents=subagents,
        middleware=[LlmUsageMiddleware()],
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {"configurable": {"thread_id": "t"}}
    await agent.ainvoke(
        agent_input(files={}, messages=[HumanMessage("go")]), config=config
    )

    values = (await agent.aget_state(config)).values
    assert set(values[LLM_USAGE_KEY]) == {"p1", "p2", "s-first", "s-second"}
    cost = thread_cost(values)
    assert cost is not None
    assert cost.request_count == 4
    assert cost.total_input_tokens == 4000
    assert cost.total_cost_usd > 0
    # Each subagent started without the parent's records, so it handed back only its own.
    assert handed == [set(), set()]
