"""The images an agent has viewed never make its request too large to send."""

import base64
from typing import Any
from unittest.mock import MagicMock

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from lib.agents.deep_agent_setup import build_deep_agent
from lib.agents.image_budget import (
    LEFT_OUT_NOTE,
    MAX_REQUEST_IMAGE_CHARS,
    fit_images,
)
from lib.agents.seen_image_redaction import SeenImageRedactionMiddleware
from lib.agents.tools.view_image import MAX_SENT_IMAGE_BYTES

# Two fit in one request, a third doesn't.
LARGE = "A" * (MAX_REQUEST_IMAGE_CHARS * 2 // 5)
LEFT_OUT = [{"type": "text", "text": LEFT_OUT_NOTE}]


def image(data: str = LARGE) -> dict[str, Any]:
    return {
        "type": "image",
        "source_type": "base64",
        "data": data,
        "mime_type": "image/png",
    }


def viewed(call_id: str, data: str = LARGE) -> ToolMessage:
    return ToolMessage(content=[image(data)], tool_call_id=call_id, id=call_id)


def shown_chars(messages: list[Any]) -> int:
    return sum(
        len(block.get("data") or block["base64"])
        for message in messages
        if isinstance(message, ToolMessage) and isinstance(message.content, list)
        for block in message.content
        if isinstance(block, dict) and block.get("type") == "image"
    )


def test_the_newest_images_are_kept_and_the_history_is_not_changed() -> None:
    history = [viewed("1"), viewed("2"), viewed("3")]

    fitted = fit_images(history)

    assert fitted[0].content == LEFT_OUT
    assert fitted[0].tool_call_id == "1", "the call still has its result"
    assert fitted[1] is history[1] and fitted[2] is history[2]
    assert history[0].content == [image()]


def test_an_older_small_image_is_not_shown_in_place_of_a_newer_large_one() -> None:
    fitted = fit_images([viewed("0", "AAAA"), viewed("1"), viewed("2"), viewed("3")])
    assert [m.content == LEFT_OUT for m in fitted] == [True, True, False, False]


def test_images_within_the_budget_are_left_alone() -> None:
    history = [HumanMessage(content="Look"), viewed("1"), viewed("2")]
    assert all(
        new is old for new, old in zip(fit_images(history), history, strict=True)
    )


def test_three_of_the_largest_images_view_image_returns_fit_together() -> None:
    encoded = len(base64.b64encode(b"x" * MAX_SENT_IMAGE_BYTES))
    assert 3 * encoded <= MAX_REQUEST_IMAGE_CHARS


def test_an_image_left_out_of_the_request_is_not_noted_as_seen() -> None:
    update = SeenImageRedactionMiddleware().after_model(
        {
            "messages": [
                viewed("1"),
                viewed("2"),
                viewed("3"),
                AIMessage(content="ok"),
            ]
        },
        MagicMock(),
    )

    assert update is not None
    # The first says it wasn't shown; the other two that they were and are now dropped.
    assert update["messages"][0].content == LEFT_OUT
    assert all("bytes omitted" in str(m.content) for m in update["messages"][1:])


class _RecordingModel(GenericFakeChatModel):
    """Answers from a script and keeps how much image data each request carried."""

    sent: list[int] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> "_RecordingModel":
        return self

    def _generate(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
        self.sent.append(shown_chars(messages))
        return super()._generate(messages, *args, **kwargs)


@pytest.mark.asyncio
async def test_a_subagent_that_views_many_figures_stays_within_the_budget() -> None:
    """The Word add-in's failure: a delegated check that viewed figure after figure."""

    @tool
    def view_image(image_reference: str) -> list[dict[str, Any]]:
        """Look at an image."""
        return [image()]

    def calls(name: str, *ids: str, **args: Any) -> AIMessage:
        return AIMessage(
            content="", tool_calls=[{"id": i, "name": name, "args": args} for i in ids]
        )

    look = {"image_reference": "x"}
    model = _RecordingModel(
        messages=iter(
            [
                calls(
                    "task",
                    "t",
                    description="Check the figures",
                    subagent_type="general-purpose",
                ),
                calls("view_image", "1", **look),
                calls("view_image", "2", **look),
                calls("view_image", "3", **look),
                calls("view_image", "4", "5", "6", **look),
                AIMessage(content="They match."),
                AIMessage(content="Done."),
            ]
        ),
        sent=[],
    )
    agent = build_deep_agent(model=model, tools=[view_image])

    result = await agent.ainvoke({"messages": [HumanMessage(content="Check")]})

    assert result["messages"][-1].text == "Done."
    one = len(LARGE)
    assert model.sent == [0, 0, one, 2 * one, 2 * one, 2 * one, 0]
