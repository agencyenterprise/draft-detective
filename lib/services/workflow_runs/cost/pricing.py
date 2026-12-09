"""Cost calculation from token usage, priced from the `genai-prices` dataset.

Prices ship inside the `genai-prices` package rather than being fetched from a
price API, so cost calculation needs no network, no cache and no staleness
handling: a new model becomes priceable by bumping the dependency. This replaced
a Langfuse-catalog lookup that priced none of the models this codebase actually
runs on -- every assessment on the RAND deployment reported no cost at all.
"""

import logging
import re
from collections.abc import Iterable, Iterator
from decimal import Decimal
from functools import lru_cache

from genai_prices import Usage, calc_price
from genai_prices.types import PriceCalculation

from lib.services.workflow_runs.cost.breakdown import (
    CostBreakdown,
    ModelCostBreakdown,
    UsageRecord,
)

logger = logging.getLogger(__name__)


# Providers report the deployed snapshot in response metadata, not the alias that
# was requested: asking for `gpt-5.6-terra` comes back as `gpt-5.6-terra-2026-07-09`
# from OpenAI, and as `gpt-5.6-terra-2026-07-09-global-aaif` through the Azure
# gateway the RAND deployment uses. `genai-prices` matches the bare dated form
# itself, so this only has to strip a trailing deployment suffix. Anchoring on the
# date keeps a genuinely different variant (`gpt-5.6-terra-mini`) from being priced
# as the base model.
_SNAPSHOT_SUFFIX = re.compile(r"-\d{4}-\d{2}-\d{2}(-.*)?$")

# `genai-prices` infers the provider from the model name, and declines names it
# cannot place on its own -- OpenAI's embedding and `-latest` models among them.
# Naming a provider resolves those. Only reached once the unqualified lookup has
# already failed, so there is no ambiguity for the order to resolve wrongly.
_FALLBACK_PROVIDERS = ("openai", "anthropic", "google")

# Nominal usage for probing whether a name resolves to a model at all. Any
# valid usage would do -- the answer does not depend on the counts.
_PROBE_USAGE = Usage(input_tokens=1)


def _model_refs(model_name: str) -> Iterator[tuple[str, str | None]]:
    """`(model_ref, provider_id)` pairs to try for `model_name`, best first."""
    aliases = [model_name]
    alias = _SNAPSHOT_SUFFIX.sub("", model_name, count=1)
    if alias != model_name:
        aliases.append(alias)

    for ref in aliases:
        yield ref, None
    for ref in aliases:
        for provider in _FALLBACK_PROVIDERS:
            yield ref, provider


@lru_cache(maxsize=512)
def _resolve(model_name: str) -> tuple[str, str | None] | None:
    """The `(model_ref, provider_id)` pair `genai-prices` accepts for this name.

    Matching a name to a model does not depend on the token counts, so it is
    probed once per name and reused. Without the cache every record re-pays for
    the failing lookup of the reported snapshot name before the alias succeeds,
    which on the Azure-gateway names is half the cost of pricing a record.

    An unknown model is reported from in here, on the cache miss, so a run with
    hundreds of records for one unpriceable model logs once rather than once per
    record. Logging every occurrence is what buried the RAND deployment's logs
    under ~1,850 identical lines a day.
    """
    for ref, provider in _model_refs(model_name):
        try:
            calc_price(_PROBE_USAGE, model_ref=ref, provider_id=provider)
        except LookupError:
            continue
        return ref, provider

    logger.warning(
        "No genai-prices entry for model %r; its usage is left out of cost. "
        "A model this codebase has adopted needs a genai-prices bump.",
        model_name,
    )
    return None


def provider_of(model_name: str) -> str | None:
    """The `genai-prices` provider id `model_name` is priced under, if any."""
    priced = _price(model_name, _PROBE_USAGE)
    return priced.provider.id if priced is not None else None


def _price(
    model_name: str, usage: Usage, service_tier: str | None = None
) -> PriceCalculation | None:
    """Price `usage` for `model_name`. None when no known model matches it.

    `genai-prices` prices a tier it knows for the model (OpenAI's flex and
    priority) and any other at standard rates.
    """
    resolved = _resolve(model_name)
    if resolved is None:
        return None
    ref, provider = resolved
    context = {"service_tier": service_tier} if service_tier else None
    return calc_price(usage, model_ref=ref, provider_id=provider, price_context=context)


def _rate_share(
    record: UsageRecord, input_total: int, tokens: int, probe: Usage
) -> Decimal:
    """What `tokens` of a request's input cost at the rate `probe` prices.

    `probe` prices the whole request size as one kind of input (all plain, or all
    cache reads): rates step up above a context threshold and apply to the whole
    request, so a smaller probe would land in a cheaper tier.
    """
    if not tokens or not input_total:
        return Decimal(0)
    priced = _price(record.model_name, probe, record.service_tier)
    if priced is None:
        return Decimal(0)
    return priced.input_price / input_total * tokens


def _cost_for_record(record: UsageRecord) -> ModelCostBreakdown | None:
    # `genai-prices` counts cache reads and writes as part of `input_tokens`, the
    # way the providers report them. `UsageRecord` holds the three disjoint (see
    # `extractor.usage_record`), so they are added back together here.
    input_total = (
        record.input_tokens + record.cache_read_tokens + record.cache_write_tokens
    )

    priced = _price(
        record.model_name,
        Usage(
            input_tokens=input_total,
            cache_read_tokens=record.cache_read_tokens,
            cache_write_tokens=record.cache_write_tokens,
            cache_write_1h_tokens=record.cache_write_1h_tokens,
            output_tokens=record.output_tokens,
        ),
        record.service_tier,
    )
    if priced is None:
        # Already logged once for this model name by `_resolve`.
        return None

    # `PriceCalculation.input_price` bundles plain input, cache reads and cache
    # writes, but the UI itemises them. Reads are priced at their own rate. With
    # writes, plain input is too, and the writes (at whichever lifetimes) are the
    # rest; without, plain input is the rest, so nothing is left to rounding.
    cache_read_cost = _rate_share(
        record,
        input_total,
        record.cache_read_tokens,
        Usage(input_tokens=input_total, cache_read_tokens=input_total),
    )
    if record.cache_write_tokens:
        input_cost = _rate_share(
            record,
            input_total,
            record.input_tokens,
            Usage(input_tokens=input_total),
        )
        cache_write_cost = priced.input_price - input_cost - cache_read_cost
    else:
        input_cost = priced.input_price - cache_read_cost
        cache_write_cost = Decimal(0)
    output_cost = priced.output_price

    return ModelCostBreakdown(
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        cache_read_tokens=record.cache_read_tokens,
        cache_write_tokens=record.cache_write_tokens,
        input_cost_usd=input_cost,
        output_cost_usd=output_cost,
        cache_read_cost_usd=cache_read_cost,
        cache_write_cost_usd=cache_write_cost,
        total_cost_usd=priced.input_price + output_cost,
    )


def _accumulate(target: ModelCostBreakdown, addition: ModelCostBreakdown) -> None:
    target.input_tokens += addition.input_tokens
    target.output_tokens += addition.output_tokens
    target.cache_read_tokens += addition.cache_read_tokens
    target.cache_write_tokens += addition.cache_write_tokens
    target.input_cost_usd += addition.input_cost_usd
    target.output_cost_usd += addition.output_cost_usd
    target.cache_read_cost_usd += addition.cache_read_cost_usd
    target.cache_write_cost_usd += addition.cache_write_cost_usd
    target.total_cost_usd += addition.total_cost_usd


def compute_cost(records: Iterable[UsageRecord]) -> CostBreakdown | None:
    """Aggregate UsageRecords into a CostBreakdown.

    Returns None when no records can be priced (no input, or every model unknown).
    """
    breakdown = CostBreakdown()
    has_any = False
    for record in records:
        per_model = _cost_for_record(record)
        if per_model is None:
            continue
        has_any = True

        bucket = breakdown.by_model.setdefault(record.model_name, ModelCostBreakdown())
        _accumulate(bucket, per_model)
        bucket.request_count += 1

        breakdown.total_input_tokens += per_model.input_tokens
        breakdown.total_output_tokens += per_model.output_tokens
        breakdown.total_cache_read_tokens += per_model.cache_read_tokens
        breakdown.total_cache_write_tokens += per_model.cache_write_tokens
        breakdown.input_cost_usd += per_model.input_cost_usd
        breakdown.output_cost_usd += per_model.output_cost_usd
        breakdown.cache_read_cost_usd += per_model.cache_read_cost_usd
        breakdown.cache_write_cost_usd += per_model.cache_write_cost_usd
        breakdown.total_cost_usd += per_model.total_cost_usd
        breakdown.request_count += 1

    return breakdown if has_any else None
