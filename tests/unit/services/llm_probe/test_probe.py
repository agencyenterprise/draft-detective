"""The startup probe raises an error that names every model that fails."""

import asyncio
import logging
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import openai
import pytest

from lib.services.llm_probe import probe
from lib.services.llm_probe.models import ModelTarget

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
def deployment_key() -> Iterator[None]:
    with patch.object(probe, "resolve_keys", return_value=[("OPENAI_API_KEY", "sk")]):
        yield


@pytest.mark.asyncio
async def test_it_passes_when_every_model_answers() -> None:
    chat, embedding = AsyncMock(), AsyncMock()
    with (
        patch.object(probe, "ping_chat", chat),
        patch.object(probe, "ping_embedding", embedding),
    ):
        await probe.probe_llms([TERRA, EMBED])
    chat.assert_awaited_once_with(TERRA, "sk")
    embedding.assert_awaited_once_with(EMBED, "sk")


@pytest.mark.asyncio
async def test_the_error_names_each_failed_model_without_the_provider_message() -> None:
    with (
        patch.object(probe, "ping_chat", AsyncMock(side_effect=not_found())),
        patch.object(probe, "ping_embedding", AsyncMock()),
        pytest.raises(RuntimeError) as raised,
    ):
        await probe.probe_llms([TERRA, EMBED])
    message = str(raised.value)
    assert "gpt-6.1-terra with OPENAI_API_KEY" in message
    assert (
        "NotFoundError, status=404, code=DeploymentNotFound, request_id=req-1"
        in message
    )
    assert "text-embedding-3-large" not in message
    assert "private prompt" not in message


@pytest.mark.asyncio
async def test_a_model_that_does_not_answer_in_time_fails() -> None:
    async def hang(_: ModelTarget, __: str) -> None:
        await asyncio.sleep(10)

    with (
        patch.object(probe, "ping_embedding", hang),
        patch.object(probe, "PING_TIMEOUT_SECONDS", 0.01),
        pytest.raises(RuntimeError, match="TimeoutError"),
    ):
        await probe.probe_llms([EMBED])


@pytest.mark.asyncio
async def test_each_distinct_key_is_pinged() -> None:
    keys = [("OPENAI_API_KEY", "sk-env"), ("MODEL_API_KEYS", "sk-model")]
    ping = AsyncMock(side_effect=[None, not_found()])
    with (
        patch.object(probe, "resolve_keys", return_value=keys),
        patch.object(probe, "ping_chat", ping),
        pytest.raises(RuntimeError) as raised,
    ):
        await probe.probe_llms([TERRA])
    assert [call.args[1] for call in ping.await_args_list] == ["sk-env", "sk-model"]
    assert "gpt-6.1-terra with MODEL_API_KEYS" in str(raised.value)
    assert "sk-" not in str(raised.value)


@pytest.mark.asyncio
async def test_a_deployment_without_keys_pings_nothing_and_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=probe.logger.name)
    ping = AsyncMock()
    with (
        patch.object(probe, "resolve_keys", return_value=[]),
        patch.object(probe, "ping_chat", ping),
    ):
        await probe.probe_llms([TERRA])
    ping.assert_not_called()
    assert "skipped" in caplog.text
    assert "succeeded" not in caplog.text


@pytest.mark.asyncio
async def test_the_chat_ping_uses_the_key_it_is_given() -> None:
    llm = MagicMock(ainvoke=AsyncMock())
    with patch.object(probe, "build_llm", return_value=llm) as build:
        await probe.ping_chat(TERRA, "sk-workflow")
    model, api_key = build.call_args.args
    assert model.model_name == "openai:gpt-6.1-terra"
    assert api_key == "sk-workflow"
    llm.ainvoke.assert_awaited_once()
