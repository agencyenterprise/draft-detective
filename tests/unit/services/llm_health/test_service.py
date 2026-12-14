"""Per-model results, the overall status, and the cache that bounds the cost."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import openai
import pytest
from fastapi import Response

from lib.api.routers.health import read_llm_health
from lib.services.llm_health import service
from lib.services.llm_health.models import LlmHealth, ModelTarget
from lib.services.llm_health.service import (
    LlmHealthChecker,
    check_target,
    ping_chat,
    run_checks,
)

TERRA = ModelTarget(
    model="gpt-6.1-terra", provider="openai", kind="chat", callers=["workflow"]
)
EMBED = ModelTarget(
    model="text-embedding-3-large",
    provider="openai",
    kind="embedding",
    callers=["workflow"],
)


def not_found() -> openai.NotFoundError:
    response = httpx2.Response(
        404,
        request=httpx2.Request("POST", "https://gateway.example/v1/responses"),
        headers={"x-request-id": "req-1"},
        json={"error": {"code": "DeploymentNotFound", "message": "private prompt"}},
    )
    return openai.NotFoundError(
        "private prompt", response=response, body=response.json()["error"]
    )


@pytest.fixture(autouse=True)
def deployment_key():
    with patch.object(service, "resolve_keys", return_value=[("OPENAI_API_KEY", "sk")]):
        yield


@pytest.mark.asyncio
async def test_a_served_model_is_ok() -> None:
    with patch.object(service, "ping_chat", AsyncMock()):
        [check] = await check_target(TERRA)
    assert check.status == "ok"
    assert check.api_key == "OPENAI_API_KEY"
    assert check.latency_ms is not None


@pytest.mark.asyncio
async def test_an_unserved_model_reports_the_error_class_status_and_code() -> None:
    with patch.object(service, "ping_chat", AsyncMock(side_effect=not_found())):
        [check] = await check_target(TERRA)
    assert check.status == "error"
    assert check.error == "NotFoundError"
    assert check.status_code == 404
    assert check.error_code == "DeploymentNotFound"
    assert check.request_id == "req-1"
    assert "private prompt" not in check.model_dump_json()


@pytest.mark.asyncio
async def test_a_slow_model_times_out() -> None:
    async def hang(_: ModelTarget, __: str) -> None:
        await asyncio.sleep(10)

    with (
        patch.object(service, "ping_embedding", hang),
        patch.object(service, "PING_TIMEOUT_SECONDS", 0.01),
    ):
        [check] = await check_target(EMBED)
    assert check.status == "error"
    assert check.error == "TimeoutError"


@pytest.mark.asyncio
async def test_a_model_without_a_deployment_key_is_skipped_not_pinged() -> None:
    ping = AsyncMock()
    with (
        patch.object(service, "resolve_keys", return_value=[]),
        patch.object(service, "ping_chat", ping),
    ):
        [check] = await check_target(TERRA)
    assert check.status == "skipped"
    assert check.reason
    ping.assert_not_called()


@pytest.mark.asyncio
async def test_the_chat_ping_is_short_unretried_and_outside_the_rate_limiter() -> None:
    llm = MagicMock(ainvoke=AsyncMock())
    with patch.object(service, "build_llm", return_value=llm) as build:
        await ping_chat(TERRA, "sk-workflow")
    model, api_key = build.call_args.args
    assert model.model_name == "openai:gpt-6.1-terra"
    assert api_key == "sk-workflow"
    assert build.call_args.kwargs["max_retries"] == 0
    assert build.call_args.kwargs["rate_limited"] is False
    assert build.call_args.kwargs["timeout"] == service.PING_TIMEOUT_SECONDS
    llm.ainvoke.assert_awaited_once()


@pytest.mark.asyncio
async def test_each_distinct_key_is_pinged_and_reported() -> None:
    keys = [("OPENAI_API_KEY", "sk-env"), ("MODEL_API_KEYS", "sk-model")]
    ping = AsyncMock(side_effect=[None, not_found()])
    with (
        patch.object(service, "resolve_keys", return_value=keys),
        patch.object(service, "ping_chat", ping),
    ):
        checks = await check_target(TERRA)
    assert [c.args[1] for c in ping.await_args_list] == ["sk-env", "sk-model"]
    assert [(c.api_key, c.status) for c in checks] == [
        ("OPENAI_API_KEY", "ok"),
        ("MODEL_API_KEYS", "error"),
    ]
    assert "sk-" not in "".join(c.model_dump_json() for c in checks)


@pytest.mark.asyncio
async def test_one_failure_makes_the_deployment_unhealthy() -> None:
    with (
        patch.object(service, "ping_chat", AsyncMock(side_effect=not_found())),
        patch.object(service, "ping_embedding", AsyncMock()),
    ):
        result = await run_checks([TERRA, EMBED])
    assert result.status == "unhealthy"
    assert result.checked == 2
    assert [m.status for m in result.models] == ["error", "ok"]


@pytest.mark.asyncio
async def test_all_skipped_is_healthy_but_shows_nothing_was_checked() -> None:
    with patch.object(service, "resolve_keys", return_value=[]):
        result = await run_checks([TERRA, EMBED])
    assert result.status == "healthy"
    assert result.checked == 0


def health(status: str) -> LlmHealth:
    return LlmHealth.model_validate(
        {"status": status, "checked_at": "2026-12-14T00:00:00Z", "checked": 1}
        | {"models": []}
    )


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.asyncio
async def test_a_healthy_result_is_cached_until_its_ttl_passes() -> None:
    runner = AsyncMock(return_value=health("healthy"))
    clock = Clock()
    checker = LlmHealthChecker(targets=lambda: [TERRA], runner=runner, clock=clock)

    await checker.check()
    clock.now = service.HEALTHY_TTL_SECONDS - 1
    await checker.check()
    assert runner.await_count == 1

    clock.now = service.HEALTHY_TTL_SECONDS + 1
    await checker.check()
    assert runner.await_count == 2


@pytest.mark.asyncio
async def test_an_unhealthy_result_is_rechecked_sooner() -> None:
    runner = AsyncMock(return_value=health("unhealthy"))
    clock = Clock()
    checker = LlmHealthChecker(targets=lambda: [TERRA], runner=runner, clock=clock)

    await checker.check()
    clock.now = service.UNHEALTHY_TTL_SECONDS + 1
    await checker.check()
    assert runner.await_count == 2


@pytest.mark.asyncio
async def test_concurrent_callers_share_one_run() -> None:
    release = asyncio.Event()
    calls = 0

    async def runner(_: list[ModelTarget]) -> LlmHealth:
        nonlocal calls
        calls += 1
        await release.wait()
        return health("healthy")

    checker = LlmHealthChecker(targets=lambda: [TERRA], runner=runner)
    waiting = [asyncio.create_task(checker.check()) for _ in range(5)]
    await asyncio.sleep(0)
    release.set()
    results = await asyncio.gather(*waiting)
    assert calls == 1
    assert {r.status for r in results} == {"healthy"}


@pytest.mark.asyncio
async def test_a_caller_never_waits_past_the_route_bound() -> None:
    async def runner(_: list[ModelTarget]) -> LlmHealth:
        await asyncio.sleep(10)
        return health("healthy")

    checker = LlmHealthChecker(targets=lambda: [TERRA], runner=runner)
    with (
        patch.object(service, "PING_TIMEOUT_SECONDS", 0.01),
        patch.object(service, "ROUTE_MARGIN_SECONDS", 0.01),
    ):
        result = await checker.check()
    assert result.status == "unhealthy"
    assert result.models[0].error == "TimeoutError"
    if checker._running:  # the shared run outlives this test's loop otherwise
        checker._running.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "code"), [("healthy", 200), ("unhealthy", 503)])
async def test_the_route_answers_503_when_a_model_fails(status: str, code: int) -> None:
    response = Response()
    with patch(
        "lib.api.routers.health.llm_health_checker",
        MagicMock(check=AsyncMock(return_value=health(status))),
    ):
        result = await read_llm_health(response)
    assert result.status == status
    assert response.status_code == code
