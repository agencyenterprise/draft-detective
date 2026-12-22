"""Every model ID this deployment sends requests for.

Workflow agents name their model as a class attribute, so the agents are found by
walking ``BaseAgent``'s subclasses. That only sees the classes whose modules are
imported, hence the registry import: it loads every workflow, and with it every
agent a workflow runs. The chat surfaces, the reasoning map and embeddings are not
``BaseAgent``s, so they are listed by hand.

A workflow run may also name its own model (``ALLOW_WORKFLOW_MODEL_OVERRIDE``, for
evals); any model is accepted there, so those cannot be listed and are left out.
"""

from collections.abc import Iterator

import lib.workflows.registry  # noqa: F401  imports every workflow's agents
from lib.agents.chat_agent import CHAT_MODELS
from lib.agents.deep_agent_setup import DEFAULT_MODEL
from lib.agents.live_report_agent import LIVE_REPORT_DEFAULT_MODEL
from lib.config.llm_models import EMBEDDING_MODEL_LARGE, LLMModel, gpt_6_1_sol_model
from lib.models.agent import BaseAgent
from lib.services.chat.title import TITLE_MODEL
from lib.services.llm_probe.models import Caller, ModelTarget


def agent_classes() -> Iterator[type[BaseAgent]]:
    """Every BaseAgent subclass defined in the app, depth first."""
    pending = list(BaseAgent.__subclasses__())
    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())
        if cls.__module__.startswith("lib."):
            yield cls


def _chat_models() -> Iterator[tuple[LLMModel, Caller]]:
    for cls in agent_classes():
        model = getattr(cls, "model", None)
        if isinstance(model, LLMModel):
            yield model, "workflow"
    yield gpt_6_1_sol_model, "workflow"  # the reasoning map
    for option in CHAT_MODELS:
        yield option.model, "chat"
    yield DEFAULT_MODEL, "chat"
    yield LIVE_REPORT_DEFAULT_MODEL, "chat"
    yield TITLE_MODEL, "chat"


def collect_targets() -> list[ModelTarget]:
    """One target per model ID, chat models first."""
    chat: dict[str, ModelTarget] = {}
    for model, caller in _chat_models():
        target = chat.setdefault(
            model.model_name,
            ModelTarget(
                model=model.name, provider=model.provider, kind="chat", callers=[]
            ),
        )
        if caller not in target.callers:
            target.callers = sorted([*target.callers, caller])
    embedding = ModelTarget(
        model=EMBEDDING_MODEL_LARGE,
        provider="openai",
        kind="embedding",
        callers=["workflow"],
    )
    return sorted(chat.values(), key=lambda t: t.model) + [embedding]
