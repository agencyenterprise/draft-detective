"""The check that runs before a user's OpenAI key is stored.

`PUT /api/users/me/api-key` stores the key only when this result is valid, so
the mapping from what OpenAI answers to `valid` is what decides whether a bad
key gets saved. The client is a real `AsyncOpenAI` over a mock transport: the
status code it turns into `AuthenticationError` or `APIError` is the SDK's own.
"""

from collections.abc import Callable

import httpx2
import pytest
from openai import AsyncOpenAI

from lib.services.preflight import service as preflight_service
from lib.services.preflight.models import (
    PreflightRequest,
    PreflightResult,
    ValidationSeverity,
)
from lib.services.preflight.service import PreflightValidationService

Handler = Callable[[httpx2.Request], httpx2.Response]
Answers = Callable[[Handler], list[str]]
ServerKey = Callable[[str | None], None]


def _models_page(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, json={"object": "list", "data": []})


def _status(code: int) -> Handler:
    def handle(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(code, json={"error": {"message": f"status {code}"}})

    return handle


def _network_down(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("connection refused", request=request)


@pytest.fixture
def openai_answers(monkeypatch: pytest.MonkeyPatch) -> Answers:
    """Route the service's client through ``handler``; return the keys it sent."""

    def install(handler: Handler) -> list[str]:
        sent_keys: list[str] = []

        def handle(request: httpx2.Request) -> httpx2.Response:
            sent_keys.append(request.headers["authorization"].removeprefix("Bearer "))
            return handler(request)

        def client(api_key: str) -> AsyncOpenAI:
            http = httpx2.AsyncClient(transport=httpx2.MockTransport(handle))
            return AsyncOpenAI(api_key=api_key, http_client=http, max_retries=0)

        monkeypatch.setattr(preflight_service, "AsyncOpenAI", client)
        return sent_keys

    return install


@pytest.fixture
def server_key(monkeypatch: pytest.MonkeyPatch) -> ServerKey:
    def set_key(value: str | None) -> None:
        monkeypatch.setattr(preflight_service.config, "OPENAI_API_KEY", value)

    return set_key


async def _validate(key: str | None) -> PreflightResult:
    return await PreflightValidationService().validate(
        PreflightRequest(openai_api_key=key)
    )


@pytest.mark.asyncio
async def test_a_key_openai_accepts_is_valid(
    openai_answers: Answers, server_key: ServerKey
) -> None:
    server_key("sk-server")
    sent = openai_answers(_models_page)

    result = await _validate("sk-user")

    assert result.valid
    assert result.issues == []
    assert sent == ["sk-user"]  # the user's key, not the server's


@pytest.mark.asyncio
async def test_without_a_user_key_the_server_key_is_checked(
    openai_answers: Answers, server_key: ServerKey
) -> None:
    server_key("sk-server")
    sent = openai_answers(_models_page)

    result = await _validate(None)

    assert result.valid
    assert sent == ["sk-server"]


@pytest.mark.asyncio
async def test_no_key_at_all_is_an_error_and_calls_nothing(
    openai_answers: Answers, server_key: ServerKey
) -> None:
    server_key(None)
    sent = openai_answers(_models_page)

    result = await _validate("")

    assert not result.valid
    assert [i.code for i in result.issues] == ["API_KEY_MISSING"]
    assert sent == []


@pytest.mark.asyncio
async def test_a_key_openai_rejects_is_invalid(
    openai_answers: Answers, server_key: ServerKey
) -> None:
    server_key(None)
    openai_answers(_status(401))

    result = await _validate("sk-revoked")

    assert not result.valid
    assert [i.code for i in result.issues] == ["API_KEY_INVALID"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("handler", "error_type"),
    [
        (_status(429), "RateLimitError"),
        (_status(500), "InternalServerError"),
        (_network_down, "APIConnectionError"),
    ],
)
async def test_other_openai_failures_block_the_key_and_name_the_error(
    openai_answers: Answers, server_key: ServerKey, handler: Handler, error_type: str
) -> None:
    """A key that couldn't be checked is not stored: these are errors, not warnings."""
    server_key(None)
    openai_answers(handler)

    result = await _validate("sk-user")

    assert not result.valid
    (issue,) = result.issues
    assert issue.code == "API_ERROR"
    assert issue.severity == ValidationSeverity.ERROR
    assert issue.details == {"error_type": error_type}


@pytest.mark.asyncio
async def test_an_unexpected_failure_is_only_a_warning(
    monkeypatch: pytest.MonkeyPatch, server_key: ServerKey
) -> None:
    """Anything outside the SDK's errors lets the key through, with a warning."""
    server_key(None)

    async def broken() -> None:
        raise RuntimeError("bug in our own code")

    def client(api_key: str) -> AsyncOpenAI:
        openai = AsyncOpenAI(api_key=api_key, max_retries=0)
        monkeypatch.setattr(openai.models, "list", broken)
        return openai

    monkeypatch.setattr(preflight_service, "AsyncOpenAI", client)

    result = await _validate("sk-user")

    assert result.valid
    (issue,) = result.issues
    assert (issue.code, issue.severity) == (
        "VALIDATION_FAILED",
        ValidationSeverity.WARNING,
    )
