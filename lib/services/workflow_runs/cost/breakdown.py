from decimal import Decimal

from pydantic import BaseModel, Field


class UsageRecord(BaseModel):
    """Token usage extracted from a single AIMessage."""

    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    # The part of `cache_write_tokens` written to Anthropic's 1-hour cache, which
    # costs more than its 5-minute one.
    cache_write_1h_tokens: int = 0
    # The provider's service tier, when it prices one apart (OpenAI's flex and
    # priority). Records stored before it was kept have None: standard rates.
    service_tier: str | None = None


class ModelCostBreakdown(BaseModel):
    """Cost and token totals for a single model."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    input_cost_usd: Decimal = Field(default=Decimal("0"))
    output_cost_usd: Decimal = Field(default=Decimal("0"))
    cache_read_cost_usd: Decimal = Field(default=Decimal("0"))
    cache_write_cost_usd: Decimal = Field(default=Decimal("0"))
    total_cost_usd: Decimal = Field(default=Decimal("0"))
    request_count: int = 0


class CostBreakdown(BaseModel):
    """Aggregated cost across all models used in a workflow run."""

    total_cost_usd: Decimal = Field(default=Decimal("0"))
    input_cost_usd: Decimal = Field(default=Decimal("0"))
    output_cost_usd: Decimal = Field(default=Decimal("0"))
    cache_read_cost_usd: Decimal = Field(default=Decimal("0"))
    cache_write_cost_usd: Decimal = Field(default=Decimal("0"))
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cache_read_tokens: int = 0
    total_cache_write_tokens: int = 0
    request_count: int = 0
    by_model: dict[str, ModelCostBreakdown] = Field(default_factory=dict)
