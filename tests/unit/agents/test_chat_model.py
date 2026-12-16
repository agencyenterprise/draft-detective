"""OpenAI tool calls stay in strict mode, as they were before langchain-openai 1.8.8."""

from typing import Any
from unittest.mock import MagicMock, patch

from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from lib.agents.chat_model import StrictToolsChatOpenAI, init_agent_chat_model
from lib.agents.deep_agent_setup import DEFAULT_MODEL, build_llm
from lib.models.agent import LangChainAgent
from lib.services.file_artifacts_service.file_artifacts_service_type import (
    FileArtifactsServiceType,
)
from lib.workflows.context import ContextSchema


@tool
def report(title: str, passage: str | None = None) -> str:
    """Report an issue."""
    return title


def _function_tools(llm: ChatOpenAI, **bind_kwargs: Any) -> list[dict]:
    """The function tools of the Responses API request ``llm`` would send."""
    bound = llm.bind_tools([report], **bind_kwargs)
    payload = llm._get_request_payload([HumanMessage("hi")], **bound.kwargs)  # type: ignore[attr-defined]
    return [t for t in payload["tools"] if t.get("type") == "function"]


def _model() -> StrictToolsChatOpenAI:
    return StrictToolsChatOpenAI(
        model="gpt-6.1-terra", api_key=SecretStr("sk-test"), reasoning={"effort": "low"}
    )


def test_tools_go_without_strict_so_the_api_applies_strict_mode() -> None:
    """The way deepagents and create_agent bind tools: no ``strict`` argument."""
    [function] = _function_tools(_model())

    assert function["name"] == "report"
    assert "strict" not in function, "strict: false lets malformed calls through"


def test_a_tool_that_sets_strict_keeps_it() -> None:
    [explicit_off] = _function_tools(_model(), strict=False)
    [explicit_on] = _function_tools(_model(), strict=True)

    assert explicit_off["strict"] is False
    assert explicit_on["strict"] is True


def test_openai_models_are_built_with_strict_tools() -> None:
    llm = init_agent_chat_model(
        model="openai:gpt-6.1-terra",
        api_key="sk-test",
        max_retries=4,
        reasoning={"effort": "medium"},
    )

    assert isinstance(llm, StrictToolsChatOpenAI)
    assert llm.model_name == "gpt-6.1-terra"
    assert llm.max_retries == 4
    assert llm.reasoning == {"effort": "medium"}


def test_other_providers_go_through_init_chat_model() -> None:
    with patch("lib.agents.chat_model.init_chat_model") as init:
        init_agent_chat_model(model="anthropic:claude-sonnet-5-5", max_retries=2)

    init.assert_called_once_with(model="anthropic:claude-sonnet-5-5", max_retries=2)


class _Agent(LangChainAgent):
    name = "Test Agent"
    description = "Test"
    timeout = 60
    reasoning = None
    output_schema = None
    model = DEFAULT_MODEL

    async def ainvoke(self, prompt_kwargs, config=None):  # type: ignore[override]
        raise NotImplementedError


def test_both_ways_our_agents_build_a_model_keep_strict_tools() -> None:
    """``build_llm`` (deep and chat agents) and ``LangChainAgent`` (the rest)."""
    context = ContextSchema(
        openai_api_key="sk-test",
        file_artifacts_service=MagicMock(spec=FileArtifactsServiceType),
        project_id="p",
    )

    assert isinstance(
        build_llm(DEFAULT_MODEL, api_key="sk-test"), StrictToolsChatOpenAI
    )
    assert isinstance(_Agent(context).create_llm(), StrictToolsChatOpenAI)
