from decimal import Decimal
from typing import Any

from genai_prices import Usage, extract_usage
from langchain_core.messages import BaseMessage

from lib.services.workflow_runs.cost.breakdown import UsageRecord
from lib.services.workflow_runs.cost.pricing import provider_of
from lib.services.workflow_runs.cost.provider_usage import provider_usage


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


def _standard_usage(usage_metadata: dict[str, Any]) -> Usage:
    """Usage from LangChain's standard keys alone, for a provider `provider_usage`
    does not handle. Its `input_tokens` includes the cache, as in `Usage`."""

    details = usage_metadata.get("input_token_details") or {}
    return Usage(
        input_tokens=int(usage_metadata.get("input_tokens") or 0),
        output_tokens=int(usage_metadata.get("output_tokens") or 0),
        cache_read_tokens=int(details.get("cache_read") or 0),
        cache_write_tokens=int(details.get("cache_creation") or 0),
    )


def _extracted_usage(
    model_name: str, usage_metadata: dict[str, Any], response_metadata: dict
) -> tuple[Usage, str | None]:
    """The call's usage as `genai-prices` reads it, and its service tier."""

    # Messages stored before langchain-core 1.0 do not name their provider.
    provider = response_metadata.get("model_provider") or provider_of(model_name)
    reported = provider_usage(provider, usage_metadata, response_metadata)
    if reported is None:
        return _standard_usage(usage_metadata), None
    try:
        extracted = extract_usage(
            reported.response,
            provider_id=reported.provider_id,
            api_flavor=reported.api_flavor,
        )
    except ValueError:
        # Stored usage missing a count genai-prices requires: reading a run's
        # cost must not fail on one message.
        return _standard_usage(usage_metadata), reported.service_tier
    return extracted.usage, reported.service_tier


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

    usage, service_tier = _extracted_usage(
        model_name, usage_metadata, response_metadata
    )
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
        service_tier=service_tier,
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
