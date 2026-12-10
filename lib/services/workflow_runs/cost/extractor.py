"""Token usage of the model calls in a workflow's state, read by `genai-prices`.

LangChain's integrations report a call's usage in `usage_metadata`, in one format
whatever the provider. `genai-prices` reads a provider's usage with a table that
maps each reported field to a count of its `Usage`, adding up fields mapped to the
same count. `LANGCHAIN_USAGE` is such a table for LangChain's format, so what the
counts mean (what `input_tokens` includes, how cache writes are split) stays in
`genai-prices`.

Two details are provider-specific in LangChain's format, and both are rows here:
langchain-openai prefixes the cache keys with the service tier on the flex and
priority tiers (`flex_cache_read`), and langchain-anthropic reports cache writes
by lifetime, setting `cache_creation` to 0. LangChain never reports two keys
for the same count at once, so adding them up gives the one it reported.
"""

from decimal import Decimal
from typing import Any

from genai_prices.types import UsageExtractor, UsageExtractorMapping
from langchain_core.messages import BaseMessage

from lib.services.workflow_runs.cost.breakdown import UsageRecord

_DETAILS = "input_token_details"
_TIERS = ("", "flex_", "priority_")


def _detail(key: str, dest: str) -> UsageExtractorMapping:
    return UsageExtractorMapping(path=[_DETAILS, key], dest=dest, required=False)


LANGCHAIN_USAGE = UsageExtractor(
    root="usage_metadata",
    mappings=[
        UsageExtractorMapping(path="input_tokens", dest="input_tokens", required=False),
        UsageExtractorMapping(
            path="output_tokens", dest="output_tokens", required=False
        ),
        *(_detail(f"{tier}cache_read", "cache_read_tokens") for tier in _TIERS),
        *(_detail(f"{tier}cache_creation", "cache_write_tokens") for tier in _TIERS),
        _detail("ephemeral_5m_input_tokens", "cache_write_tokens"),
        _detail("ephemeral_1h_input_tokens", "cache_write_tokens"),
        _detail("ephemeral_1h_input_tokens", "cache_write_1h_tokens"),
    ],
)


def _get_attr_or_key(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _response_metadata(message: Any) -> dict[str, Any]:
    response_metadata = _get_attr_or_key(message, "response_metadata") or {}
    return response_metadata if isinstance(response_metadata, dict) else {}


def _resolve_model_name(response_metadata: dict[str, Any]) -> str | None:
    """Read model name from response_metadata. Returns None if not found."""
    # Anthropic uses "model_name", OpenAI uses "model"
    return response_metadata.get("model_name") or response_metadata.get("model")


def _tokens(count: float | Decimal | None) -> int:
    """A token count from `Usage`, whose counts are typed as any number."""
    return int(count or 0)


def usage_record(message: Any) -> UsageRecord | None:
    """Build a UsageRecord from a single message, or return None if no usage data."""
    usage_metadata = _get_attr_or_key(message, "usage_metadata")
    if not usage_metadata or not isinstance(usage_metadata, dict):
        return None

    response_metadata = _response_metadata(message)
    model_name = _resolve_model_name(response_metadata)
    if not model_name:
        return None

    try:
        _, usage = LANGCHAIN_USAGE.extract({"usage_metadata": usage_metadata})
    except ValueError:
        return None  # no count at all: nothing to price
    # `Usage.input_tokens` includes the prompt-cache reads and writes. They are
    # priced at their own rates, a write costing more than plain input, so
    # `UsageRecord` keeps the three disjoint.
    cache_read = _tokens(usage.cache_read_tokens)
    cache_write = _tokens(usage.cache_write_tokens)
    return UsageRecord(
        model_name=model_name,
        input_tokens=max(_tokens(usage.input_tokens) - cache_read - cache_write, 0),
        output_tokens=_tokens(usage.output_tokens),
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        cache_write_1h_tokens=_tokens(usage.cache_write_1h_tokens),
        # OpenAI's flex and priority tiers are priced apart; others are standard.
        service_tier=response_metadata.get("service_tier"),
    )


def walk_state_for_usage(state: Any) -> list[UsageRecord]:
    """Recursively walk a workflow state and collect token usage from all messages.

    Handles:
    - BaseMessage instances
    - Serialized message dicts (any dict carrying a usage_metadata key)
    - Messages nested anywhere: top-level lists, dicts, Pydantic models
    """
    records: list[UsageRecord] = []
    _walk(state, records, _seen=set())
    return records


def _walk(node: Any, records: list[UsageRecord], _seen: set) -> None:
    if node is None or isinstance(node, (str, int, float, bool, bytes)):
        return

    obj_id = id(node)
    if obj_id in _seen:
        return
    _seen.add(obj_id)

    # Live BaseMessage
    if isinstance(node, BaseMessage):
        record = usage_record(node)
        if record is not None:
            records.append(record)
        return

    # Serialized message dict (has usage_metadata key)
    if isinstance(node, dict) and "usage_metadata" in node:
        record = usage_record(node)
        if record is not None:
            records.append(record)
        # Don't return — keep walking in case there are nested message lists too

    if isinstance(node, dict):
        for value in node.values():
            _walk(value, records, _seen)
        return

    if isinstance(node, (list, tuple, set)):
        for item in node:
            _walk(item, records, _seen)
        return

    # Pydantic model — iterate field values directly (preserves BaseMessage instances)
    node_type = type(node)
    if hasattr(node_type, "model_fields"):
        for field_name in node_type.model_fields:
            _walk(getattr(node, field_name, None), records, _seen)
        return

    if hasattr(node, "__dict__"):
        _walk(vars(node), records, _seen)
