"""Scripted delegations and isolated helper results. No provider calls."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolCall

from lib.agents.reasoning_map.agent import TaskOutput
from lib.agents.reasoning_map.tool import DECISIONS, MAP_JSON
from lib.workflows.context import ContextSchema
from tests.unit.agents.reasoning_map.map_fixture import REPORT, a_map, as_json


class FakeCoordinator(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeCoordinator":
        return self


def delegate(*targets: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            ToolCall(
                name="task",
                id=str(uuid.uuid4()),
                args={
                    "subagent_type": "mapper"
                    if target in ("draft", "review")
                    else "map-checker",
                    "target": target,
                    "description": f"Please handle {target}.",
                },
            )
            for target in targets
        ],
        usage_metadata={"input_tokens": 5, "output_tokens": 1, "total_tokens": 6},
        response_metadata={"model_name": "gpt-4o"},
    )


def turns() -> Iterator[AIMessage]:
    while True:
        yield delegate("draft")
        yield delegate("map", "C1", "R1")
        yield delegate("review")
        yield AIMessage(content="The checked map is ready.")


async def fake_task(
    context: ContextSchema, inputs: dict[str, str], outputs: list[str], instruction: str
) -> TaskOutput:
    assert inputs["/main.md"] == REPORT
    written = {
        p: p.split("/")[-1].removesuffix(".md") + ": no findings" for p in outputs
    }
    if DECISIONS in outputs:
        written[DECISIONS] = "No findings."
    if MAP_JSON in outputs:
        written[MAP_JSON] = inputs.get(MAP_JSON, as_json(a_map()))
    if MAP_JSON in inputs and outputs == [MAP_JSON]:
        corrected = json.loads(inputs[MAP_JSON])
        corrected["audience"] = "Governors"
        written[MAP_JSON] = json.dumps(corrected)
    if DECISIONS in outputs:
        assert {p for p in inputs if p.startswith("/map-checks/")} == {
            "/map-checks/C1.md",
            "/map-checks/R1.md",
            "/map-checks/map.md",
        }
    # Exercise the same nested LangChain callbacks as a real helper.
    reply = AIMessage(
        content="Checked",
        usage_metadata={"input_tokens": 10, "output_tokens": 2, "total_tokens": 12},
        response_metadata={"model_name": "gpt-4o"},
    )
    await GenericFakeChatModel(messages=iter([reply])).ainvoke(instruction)
    return TaskOutput(files=written, summary=reply.text)
