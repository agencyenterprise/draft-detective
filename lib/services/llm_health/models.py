"""What the LLM health check pings and what it reports."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ModelKind = Literal["chat", "embedding"]
# Workflow agents take OPENAI_API_KEY before a MODEL_API_KEYS entry; the chat
# surfaces take them the other way round.
Caller = Literal["workflow", "chat"]
KeySource = Literal["OPENAI_API_KEY", "MODEL_API_KEYS"]


class ModelTarget(BaseModel):
    """A model ID the deployment sends requests for."""

    model: str = Field(description="The model ID as sent to the LLM endpoint.")
    provider: str
    kind: ModelKind
    callers: list[Caller] = Field(
        description="Which key orders reach this model: each may pick another key."
    )


class ModelCheck(BaseModel):
    model: str = Field(description="The model ID as sent to the LLM endpoint.")
    kind: ModelKind
    status: Literal["ok", "error", "skipped"]
    api_key: KeySource | None = Field(
        default=None,
        description="Which configured key was used. Each distinct key gets its own entry.",
    )
    latency_ms: int | None = None
    error: str | None = Field(
        default=None, description="The exception class, e.g. NotFoundError."
    )
    status_code: int | None = None
    error_code: str | None = Field(
        default=None,
        description="The provider's error code, e.g. DeploymentNotFound.",
    )
    request_id: str | None = None
    reason: str | None = Field(
        default=None, description="Why a model was skipped rather than pinged."
    )


class LlmHealth(BaseModel):
    status: Literal["healthy", "unhealthy"]
    checked_at: datetime
    checked: int = Field(
        description="How many models were pinged. Zero means every model was skipped."
    )
    models: list[ModelCheck]
