"""Usage records built from messages the LangChain integrations construct.

Each fixture is a response body as the provider returns it, turned into a message
by the integration's own code (no network). The record must hold the counts
`genai-prices` reads from the provider's own usage, so a change in how LangChain
renames usage fails here.
"""

from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock, patch

from anthropic.types import Message
from anthropic.types import Usage as AnthropicUsage
from genai_prices import extract_usage
from langchain_anthropic import ChatAnthropic
from langchain_anthropic.chat_models import _create_usage_metadata
from langchain_core.messages import AIMessage
from langchain_openai.chat_models.base import (
    _construct_lc_result_from_responses_api,
)
from langchain_openai.chat_models.base import (
    _create_usage_metadata as _create_chat_usage_metadata,
)
from openai.types.responses import Response
from pydantic import SecretStr

from lib.services.workflow_runs.cost.breakdown import UsageRecord
from lib.services.workflow_runs.cost.extractor import usage_record
from lib.services.workflow_runs.cost.pricing import compute_cost

OPENAI_USAGE = {
    "input_tokens": 12_000,
    "input_tokens_details": {"cached_tokens": 8_000, "cache_write_tokens": 3_000},
    "output_tokens": 900,
    "output_tokens_details": {"reasoning_tokens": 600},
    "total_tokens": 12_900,
}

ANTHROPIC_USAGE = {
    "input_tokens": 12,
    "cache_creation_input_tokens": 500,
    "cache_read_input_tokens": 4_000,
    "output_tokens": 80,
    "cache_creation": {
        "ephemeral_5m_input_tokens": 300,
        "ephemeral_1h_input_tokens": 200,
    },
    "server_tool_use": {"web_search_requests": 2, "web_fetch_requests": 0},
    "service_tier": "standard",
}


def _responses_message(model: str, service_tier: str | None) -> AIMessage:
    body: dict[str, Any] = {
        "id": "resp_1",
        "object": "response",
        "created_at": 1_765_300_000,
        "status": "completed",
        "model": model,
        "output": [
            {
                "type": "message",
                "id": "msg_1",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": "hi", "annotations": []}],
            }
        ],
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
        "usage": OPENAI_USAGE,
    }
    if service_tier:
        body["service_tier"] = service_tier
    result = _construct_lc_result_from_responses_api(Response.model_validate(body))
    message = result.generations[0].message
    assert isinstance(message, AIMessage)
    return message


def _anthropic_message() -> AIMessage:
    """A Claude call that was not streamed, through langchain-core's invoke, which
    merges the raw response fields into `response_metadata`."""

    response = Message.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-sonnet-4-5-20250929",
            "content": [{"type": "text", "text": "hi"}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": ANTHROPIC_USAGE,
        }
    )
    model = ChatAnthropic(
        model_name="claude-sonnet-4-5", api_key=SecretStr("x"), timeout=None, stop=None
    )
    raw_response = MagicMock(parse=MagicMock(return_value=response))
    with patch.object(ChatAnthropic, "_create", return_value=raw_response):
        return model.invoke("hi")


def _expected(raw: dict[str, Any], provider_id: str, api_flavor: str) -> tuple:
    usage = extract_usage(
        {"usage": raw}, provider_id=provider_id, api_flavor=api_flavor
    ).usage
    read, written = (
        int(usage.cache_read_tokens or 0),
        int(usage.cache_write_tokens or 0),
    )
    return (
        int(usage.input_tokens or 0) - read - written,
        read,
        written,
        int(usage.cache_write_1h_tokens or 0),
        usage.output_tokens,
    )


def _counts(record: UsageRecord | None) -> tuple:
    assert record is not None
    return (
        record.input_tokens,
        record.cache_read_tokens,
        record.cache_write_tokens,
        record.cache_write_1h_tokens,
        record.output_tokens,
    )


def test_openai_responses_usage_matches_the_provider_usage():
    record = usage_record(_responses_message("gpt-5.6-terra-2026-07-09", None))
    assert _counts(record) == _expected(OPENAI_USAGE, "openai", "responses")
    assert _counts(record) == (1_000, 8_000, 3_000, 0, 900)


def test_flex_usage_keeps_its_cache_counts_and_tier():
    # langchain-openai prefixes the detail keys with the tier: `flex_cache_read`.
    record = usage_record(_responses_message("gpt-5.6-terra-2026-07-09", "flex"))
    assert _counts(record) == (1_000, 8_000, 3_000, 0, 900)
    assert record is not None and record.service_tier == "flex"


def test_openai_chat_completions_priority_usage():
    raw = {
        "prompt_tokens": 12_000,
        "prompt_tokens_details": {"cached_tokens": 8_000, "cache_write_tokens": 3_000},
        "completion_tokens": 900,
        "completion_tokens_details": {"reasoning_tokens": 600},
    }
    message = AIMessage(
        content="",
        response_metadata={
            "model_name": "gpt-5.6-terra",
            "model_provider": "openai",
            "service_tier": "priority",
        },
        usage_metadata=_create_chat_usage_metadata(raw, "priority"),
    )
    record = usage_record(message)
    assert _counts(record) == (1_000, 8_000, 3_000, 0, 900)
    assert record is not None and record.service_tier == "priority"


def test_anthropic_usage_is_read_as_the_provider_reported_it():
    message = _anthropic_message()
    assert message.response_metadata["usage"]["cache_creation_input_tokens"] == 500
    record = usage_record(message)
    assert _counts(record) == _expected(ANTHROPIC_USAGE, "anthropic", "default")
    assert _counts(record) == (12, 4_000, 500, 200, 80)
    assert record is not None and record.service_tier == "standard"


def test_streamed_anthropic_usage_is_rebuilt_from_usage_metadata():
    # A streamed call keeps only langchain-anthropic's renaming of the usage.
    message = AIMessage(
        content="",
        response_metadata={
            "model_name": "claude-sonnet-4-5-20250929",
            "model_provider": "anthropic",
        },
        usage_metadata=_create_usage_metadata(
            AnthropicUsage.model_validate(ANTHROPIC_USAGE)
        ),
    )
    assert _counts(usage_record(message)) == (12, 4_000, 500, 200, 80)


def test_gateway_model_without_a_provider_is_read_as_openai():
    """RAND's Azure gateway reports names like this one, and a message may not
    name its provider."""

    message = _responses_message("gpt-5.6-terra-2026-07-09-global-aaif", "flex")
    del message.response_metadata["model_provider"]
    record = usage_record(message)
    assert _counts(record) == (1_000, 8_000, 3_000, 0, 900)
    assert record is not None and record.service_tier == "flex"


def test_flex_is_priced_below_standard_for_a_gateway_model():
    usage = dict(
        model_name="gpt-5.6-terra-2026-07-09-global-aaif",
        input_tokens=1_000,
        cache_read_tokens=8_000,
        cache_write_tokens=3_000,
        output_tokens=900,
    )
    standard = compute_cost([UsageRecord(**usage)])
    flex = compute_cost([UsageRecord(**usage, service_tier="flex")])
    assert standard is not None and flex is not None
    assert flex.total_cost_usd < standard.total_cost_usd
    parts = (
        flex.input_cost_usd
        + flex.cache_read_cost_usd
        + flex.cache_write_cost_usd
        + flex.output_cost_usd
    )
    assert parts == flex.total_cost_usd


def test_unknown_tier_is_priced_at_standard_rates():
    usage = dict(model_name="gpt-5.6-terra", input_tokens=1_000, output_tokens=100)
    standard = compute_cost([UsageRecord(**usage)])
    default = compute_cost([UsageRecord(**usage, service_tier="default")])
    assert standard is not None and default is not None
    assert default.total_cost_usd == standard.total_cost_usd > Decimal(0)


def test_malformed_raw_usage_falls_back_to_usage_metadata():
    message = AIMessage(
        content="",
        response_metadata={
            "model_name": "claude-sonnet-4-5",
            "model_provider": "anthropic",
            "usage": {"cache_read_input_tokens": 10},
        },
        usage_metadata={
            "input_tokens": 110,
            "output_tokens": 5,
            "total_tokens": 115,
            "input_token_details": {"cache_read": 10},
        },
    )
    assert _counts(usage_record(message)) == (100, 10, 0, 0, 5)
