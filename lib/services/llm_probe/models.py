"""What the startup LLM probe sends requests for."""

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
