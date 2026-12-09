"""A model call's usage as its provider reported it, for `genai-prices` to read.

`genai-prices` keeps a mapping from each provider's own usage format to its
`Usage` (`extract_usage`): which counts include the cache, how a provider reports
cache writes by lifetime, and so on. Reading the provider's format through it
keeps that knowledge out of this codebase.

The provider's usage survives on a message only sometimes. langchain-anthropic
keeps it in `response_metadata["usage"]` for a call that was not streamed.
langchain-openai never does: it parses the response and keeps only a few fields.
Otherwise the integration's `usage_metadata` is a renaming of the provider's
usage, so this module renames it back. That undoes only what LangChain did; what
the numbers mean is left to `genai-prices`. The tests round-trip provider usage
through each integration's own conversion, so a change on LangChain's side fails
them.
"""

from typing import Any

from pydantic import BaseModel


class ProviderUsage(BaseModel):
    """A response body holding usage in its provider's format, and how to read it."""

    provider_id: str
    api_flavor: str = "default"
    response: dict[str, Any]
    # The tier the call ran on (OpenAI's flex is half price), for `calc_price`.
    service_tier: str | None = None


def provider_usage(
    provider: str | None, usage_metadata: dict[str, Any], response_metadata: dict
) -> ProviderUsage | None:
    """The provider's usage for a message, or None for a provider not handled here."""

    if provider == "anthropic":
        raw = response_metadata.get("usage")
        if not isinstance(raw, dict):
            raw = _anthropic_usage(usage_metadata)
        return ProviderUsage(
            provider_id="anthropic",
            response={"usage": raw},
            service_tier=raw.get("service_tier"),
        )
    if provider == "openai":
        tier = response_metadata.get("service_tier")
        return ProviderUsage(
            provider_id="openai",
            api_flavor="responses",
            response={"usage": _openai_usage(usage_metadata, tier)},
            service_tier=tier,
        )
    return None


def _count(details: dict[str, Any], key: str) -> int:
    return int(details.get(key) or 0)


def _openai_usage(usage_metadata: dict[str, Any], tier: str | None) -> dict:
    """Undo langchain-openai's `_create_usage_metadata_responses` (and its Chat
    Completions twin, which renames the same counts).

    On the flex and priority tiers it prefixes the detail keys with the tier
    (`flex_cache_read`), and adds a key named after the tier, which is dropped.
    """

    prefix = f"{tier}_" if tier in ("flex", "priority") else ""
    inputs = usage_metadata.get("input_token_details") or {}
    outputs = usage_metadata.get("output_token_details") or {}
    return {
        "input_tokens": _count(usage_metadata, "input_tokens"),
        "output_tokens": _count(usage_metadata, "output_tokens"),
        "input_tokens_details": {
            "cached_tokens": _count(inputs, f"{prefix}cache_read"),
            "cache_write_tokens": _count(inputs, f"{prefix}cache_creation"),
        },
        "output_tokens_details": {
            "reasoning_tokens": _count(outputs, f"{prefix}reasoning"),
        },
    }


def _anthropic_usage(usage_metadata: dict[str, Any]) -> dict:
    """Undo langchain-anthropic's `_create_usage_metadata`.

    It adds the cache reads and writes into `input_tokens`, which Anthropic
    reports apart. When Anthropic reports its writes by cache lifetime, it copies
    the two buckets and zeroes `cache_creation`.
    """

    inputs = usage_metadata.get("input_token_details") or {}
    by_lifetime = {
        key: _count(inputs, key)
        for key in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens")
        if key in inputs
    }
    read = _count(inputs, "cache_read")
    written = max(_count(inputs, "cache_creation"), sum(by_lifetime.values()))
    raw: dict[str, Any] = {
        "input_tokens": max(_count(usage_metadata, "input_tokens") - read - written, 0),
        "cache_read_input_tokens": read,
        "cache_creation_input_tokens": written,
        "output_tokens": _count(usage_metadata, "output_tokens"),
    }
    if by_lifetime:
        raw["cache_creation"] = by_lifetime
    return raw
