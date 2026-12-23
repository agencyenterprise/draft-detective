"""Ping every model ID the deployment uses, once, when the API starts.

A model the LLM endpoint does not serve (an unknown alias on a gateway, a model left
off its allowlist) fails every workflow on it while the pods stay healthy. A
models-list call would not catch that, so each model gets one tiny real request,
through the same clients the agents use.

Run by scripts/start_api.sh in the background, once per container, next to the server:
a failure raises a ``RuntimeError`` for the monitors to alert on, and neither delays nor
stops the API.

    uv run python -m lib.services.llm_probe.probe
"""

import asyncio
import logging

from lib.agents.deep_agent_setup import build_llm
from lib.config.llm_diagnostics import capture_http_error
from lib.config.llm_models import LLMModel, init_embeddings
from lib.config.logger import setup_logger
from lib.services.llm_probe.keys import resolve_keys
from lib.services.llm_probe.models import KeySource, ModelTarget
from lib.services.llm_probe.targets import collect_targets

logger = logging.getLogger(__name__)

# How long one model may take, its retries and the shared rate limiter's wait included.
PING_TIMEOUT_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 20
MAX_RETRIES = 2
PING_PROMPT = "Reply with OK."


async def probe_llms(targets: list[ModelTarget]) -> None:
    """Raise a RuntimeError naming every model that failed its ping.

    A model without a deployment key is left out: those deployments run on their
    users' own keys. So is a provider other than OpenAI, which ``build_llm`` can't build.
    """
    pings = [
        _failure_of(target, source, key)
        for target in targets
        if target.provider == "openai"
        for source, key in resolve_keys(target)
    ]
    if not pings:
        logger.info("LLM startup probe skipped: no API key configured")
        return
    failures = [failure for failure in await asyncio.gather(*pings) if failure]
    if failures:
        raise RuntimeError(
            f"LLM startup probe failed for {len(failures)} of {len(pings)} pings: "
            + "; ".join(failures)
        )
    logger.info("LLM startup probe: %d pings succeeded", len(pings))


async def _failure_of(target: ModelTarget, source: KeySource, key: str) -> str | None:
    """What went wrong with one model's ping, or None when it answered."""
    ping = ping_chat if target.kind == "chat" else ping_embedding
    try:
        await asyncio.wait_for(ping(target, key), PING_TIMEOUT_SECONDS)
    except Exception as exc:
        return f"{target.model} with {source} ({_describe(exc)})"
    return None


async def ping_chat(target: ModelTarget, api_key: str) -> None:
    llm = build_llm(
        LLMModel(provider=target.provider, name=target.model),
        api_key,
        reasoning={"effort": "low", "summary": "auto"},
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )
    await llm.ainvoke(PING_PROMPT)


async def ping_embedding(target: ModelTarget, api_key: str) -> None:
    await init_embeddings(target.model, api_key).aembed_query(PING_PROMPT)


def _describe(exc: Exception) -> str:
    """The error's class, HTTP status, provider code and request id.

    Never its message or response body, which can carry request data.
    """
    http = capture_http_error(exc) or {}
    code = http.get("code") or (http.get("response_error") or {}).get("code")
    details = {
        "status": http.get("status_code"),
        "code": code,
        "request_id": http.get("request_id"),
    }
    return ", ".join(
        [type(exc).__name__, *(f"{k}={v}" for k, v in details.items() if v is not None)]
    )


if __name__ == "__main__":
    setup_logger()
    asyncio.run(probe_llms(collect_targets()))
