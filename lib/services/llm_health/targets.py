"""Every model ID this deployment sends requests for.

Workflow agents name their model as a class attribute, so the agents are found by
walking ``BaseAgent``'s subclasses. That only sees the classes whose modules are
imported, hence the registry import: it loads every workflow, and with it every
agent a workflow runs. The chat surfaces and embeddings are not agents, so they are
listed by hand.

A workflow run may also name its own model (``ALLOW_WORKFLOW_MODEL_OVERRIDE``, for
evals); any model is accepted there, so those cannot be listed and are left out.
"""

from collections.abc import Iterator

import lib.workflows.registry  # noqa: F401  imports every workflow's agents
from lib.agents.chat_agent import CHAT_MODELS
from lib.agents.deep_agent_setup import DEFAULT_MODEL
from lib.agents.live_report_agent import LIVE_REPORT_DEFAULT_MODEL
from lib.config.llm_models import EMBEDDING_MODEL_LARGE, LLMModel
from lib.models.agent import BaseAgent
from lib.services.chat.title import TITLE_MODEL
from lib.services.llm_health.models import ModelTarget


def agent_classes() -> Iterator[type[BaseAgent]]:
    """Every BaseAgent subclass defined in the app, depth first."""
    pending = list(BaseAgent.__subclasses__())
    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())
        if cls.__module__.startswith("lib."):
            yield cls


def _chat_models() -> Iterator[LLMModel]:
    for cls in agent_classes():
        model = getattr(cls, "model", None)
        if isinstance(model, LLMModel):
            yield model
    for option in CHAT_MODELS:
        yield option.model
    yield DEFAULT_MODEL
    yield LIVE_REPORT_DEFAULT_MODEL
    yield TITLE_MODEL


def collect_targets() -> list[ModelTarget]:
    """One target per model ID, chat models first."""
    chat = {
        model.model_name: ModelTarget(
            model=model.name, provider=model.provider, kind="chat"
        )
        for model in _chat_models()
    }
    embedding = ModelTarget(
        model=EMBEDDING_MODEL_LARGE, provider="openai", kind="embedding"
    )
    return sorted(chat.values(), key=lambda t: t.model) + [embedding]
