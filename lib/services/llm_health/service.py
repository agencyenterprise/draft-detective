"""Ping every model ID the deployment uses, through the same clients the agents use.

A model the LLM endpoint does not serve (an unknown alias on a gateway, a model left
off its allowlist) fails every workflow on it while the pods stay healthy. A
models-list call would not catch that, so each model gets one tiny real request.

The result is cached per process and concurrent callers share one run, so polling
the route often costs one round of pings per TTL at most.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from lib.agents.deep_agent_setup import build_llm
from lib.config.llm_diagnostics import capture_http_error
from lib.config.llm_models import LLMModel, init_embeddings
from lib.services.llm_health.keys import resolve_keys
from lib.services.llm_health.models import (
    KeySource,
    LlmHealth,
    ModelCheck,
    ModelTarget,
)
from lib.services.llm_health.targets import collect_targets

logger = logging.getLogger(__name__)

# How long one model's ping may take. The route answers within this plus
# ROUTE_MARGIN_SECONDS, even when it waits on a run another caller started.
PING_TIMEOUT_SECONDS = 20
ROUTE_MARGIN_SECONDS = 2
HEALTHY_TTL_SECONDS = 300
UNHEALTHY_TTL_SECONDS = 60
PING_PROMPT = "Reply with OK."
PING_MAX_TOKENS = 16


async def ping_chat(target: ModelTarget, api_key: str) -> None:
    llm = build_llm(
        LLMModel(provider=target.provider, name=target.model),
        api_key,
        reasoning={"effort": "low", "summary": "auto"},
        timeout=PING_TIMEOUT_SECONDS,
        max_retries=0,
        max_tokens=PING_MAX_TOKENS,
        rate_limited=False,
    )
    await llm.ainvoke(PING_PROMPT)


async def ping_embedding(target: ModelTarget, api_key: str) -> None:
    embeddings = init_embeddings(target.model, api_key)
    await embeddings.aembed_query(PING_PROMPT)


def _skipped(target: ModelTarget, reason: str) -> ModelCheck:
    return ModelCheck(
        model=target.model, kind=target.kind, status="skipped", reason=reason
    )


def _failure(
    target: ModelTarget, source: KeySource, exc: BaseException, latency_ms: int
) -> ModelCheck:
    """Only allowlisted fields: never the message or the response body."""
    http = capture_http_error(exc) or {}
    code = http.get("code") or (http.get("response_error") or {}).get("code")
    return ModelCheck(
        model=target.model,
        kind=target.kind,
        status="error",
        api_key=source,
        latency_ms=latency_ms,
        error=type(exc).__name__,
        status_code=http.get("status_code"),
        error_code=str(code) if code is not None else None,
        request_id=http.get("request_id"),
    )


async def _ping_with(target: ModelTarget, source: KeySource, key: str) -> ModelCheck:
    ping = ping_chat if target.kind == "chat" else ping_embedding
    started = time.monotonic()
    try:
        await asyncio.wait_for(ping(target, key), PING_TIMEOUT_SECONDS)
    except Exception as exc:  # noqa: BLE001 - every failure is a result to report
        latency_ms = round((time.monotonic() - started) * 1000)
        logger.warning("LLM health: %s failed", target.model, exc_info=True)
        return _failure(target, source, exc, latency_ms)
    return ModelCheck(
        model=target.model,
        kind=target.kind,
        status="ok",
        api_key=source,
        latency_ms=round((time.monotonic() - started) * 1000),
    )


async def check_target(target: ModelTarget) -> list[ModelCheck]:
    """One result per distinct key the model's callers send."""
    if target.provider != "openai":
        return [_skipped(target, f"provider {target.provider!r} is not checked")]
    keys = resolve_keys(target)
    if not keys:
        return [_skipped(target, "no deployment API key: users bring their own")]
    return list(
        await asyncio.gather(*(_ping_with(target, src, key) for src, key in keys))
    )


async def run_checks(targets: list[ModelTarget]) -> LlmHealth:
    per_target = await asyncio.gather(*(check_target(t) for t in targets))
    checks = [check for checks in per_target for check in checks]
    failed = any(c.status == "error" for c in checks)
    return LlmHealth(
        status="unhealthy" if failed else "healthy",
        checked_at=datetime.now(UTC),
        checked=sum(c.status != "skipped" for c in checks),
        models=list(checks),
    )


def _timed_out(targets: list[ModelTarget]) -> LlmHealth:
    """What a caller gets when the shared run outlasts the route's bound."""
    return LlmHealth(
        status="unhealthy",
        checked_at=datetime.now(UTC),
        checked=0,
        models=[
            ModelCheck(
                model=t.model,
                kind=t.kind,
                status="error",
                error="TimeoutError",
            )
            for t in targets
        ],
    )


class LlmHealthChecker:
    """Caches the last result and lets concurrent callers share one run."""

    def __init__(
        self,
        targets: Callable[[], list[ModelTarget]] = collect_targets,
        runner: Callable[[list[ModelTarget]], Awaitable[LlmHealth]] = run_checks,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._targets = targets
        self._runner = runner
        self._clock = clock
        self._result: LlmHealth | None = None
        self._expires_at = 0.0
        self._running: asyncio.Task[LlmHealth] | None = None

    async def check(self) -> LlmHealth:
        if self._result is not None and self._clock() < self._expires_at:
            return self._result
        if self._running is None:
            self._running = asyncio.create_task(self._run())
        try:
            return await asyncio.wait_for(
                asyncio.shield(self._running),
                PING_TIMEOUT_SECONDS + ROUTE_MARGIN_SECONDS,
            )
        except TimeoutError:
            return _timed_out(self._targets())

    async def _run(self) -> LlmHealth:
        try:
            result = await self._runner(self._targets())
        finally:
            self._running = None
        ttl = (
            HEALTHY_TTL_SECONDS if result.status == "healthy" else UNHEALTHY_TTL_SECONDS
        )
        self._result, self._expires_at = result, self._clock() + ttl
        return result


llm_health_checker = LlmHealthChecker()
