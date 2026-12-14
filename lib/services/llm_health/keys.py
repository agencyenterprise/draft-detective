"""Which configured API key each caller of a model authenticates with."""

from lib.config.env import config, get_model_api_key
from lib.services.llm_health.models import Caller, KeySource, ModelTarget


def resolve_keys(target: ModelTarget) -> list[tuple[KeySource, str]]:
    """Each distinct key some caller of this model sends, with where it comes from.

    Workflow agents take the run's key, which is OPENAI_API_KEY when the user has
    none (``runner.create_context``), before a MODEL_API_KEYS entry
    (``LangChainAgent._resolve_api_key``). The chat surfaces take the MODEL_API_KEYS
    entry first (``build_llm``, chat titles). Embeddings take only the run's key.
    With both set and different, a model both kinds of caller use is reached with
    two keys, and each is checked.
    """
    env = config.OPENAI_API_KEY
    per_model = get_model_api_key(target.model)
    env_entry: tuple[KeySource, str | None] = ("OPENAI_API_KEY", env)
    model_entry: tuple[KeySource, str | None] = ("MODEL_API_KEYS", per_model)
    orders: dict[Caller, list[tuple[KeySource, str | None]]] = {
        "workflow": [env_entry]
        if target.kind == "embedding"
        else [env_entry, model_entry],
        "chat": [model_entry, env_entry],
    }
    found: dict[str, KeySource] = {}
    for caller in target.callers:
        for source, key in orders[caller]:
            if key:
                found.setdefault(key, source)
                break
    return [(source, key) for key, source in found.items()]
