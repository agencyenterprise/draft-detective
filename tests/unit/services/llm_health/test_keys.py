"""The ping authenticates with the key each caller of a model actually sends."""

from unittest.mock import patch

import pytest

from lib.services.llm_health import keys
from lib.services.llm_health.keys import resolve_keys
from lib.services.llm_health.models import Caller, ModelKind, ModelTarget


def target(callers: list[Caller], kind: ModelKind = "chat") -> ModelTarget:
    return ModelTarget(model="m", provider="openai", kind=kind, callers=callers)


def resolve(t: ModelTarget, env: str | None, per_model: str | None) -> list:
    with (
        patch.object(keys.config, "OPENAI_API_KEY", env),
        patch.object(keys, "get_model_api_key", return_value=per_model),
    ):
        return resolve_keys(t)


@pytest.mark.parametrize(
    ("callers", "kind", "expected"),
    [
        (["workflow"], "chat", [("OPENAI_API_KEY", "env")]),
        (["chat"], "chat", [("MODEL_API_KEYS", "model")]),
        (
            ["chat", "workflow"],
            "chat",
            [("MODEL_API_KEYS", "model"), ("OPENAI_API_KEY", "env")],
        ),
        (["workflow"], "embedding", [("OPENAI_API_KEY", "env")]),
    ],
)
def test_with_both_keys_set_each_caller_order_picks_its_own(
    callers: list[Caller], kind: ModelKind, expected: list
) -> None:
    assert resolve(target(callers, kind), "env", "model") == expected


def test_one_key_shared_by_every_caller_is_pinged_once() -> None:
    assert resolve(target(["chat", "workflow"]), "same", "same") == [
        ("MODEL_API_KEYS", "same")
    ]


def test_each_order_falls_back_to_the_other_key() -> None:
    assert resolve(target(["workflow"]), None, "model") == [("MODEL_API_KEYS", "model")]
    assert resolve(target(["chat"]), "env", None) == [("OPENAI_API_KEY", "env")]


def test_embeddings_never_use_a_per_model_key() -> None:
    assert resolve(target(["workflow"], "embedding"), None, "model") == []


def test_no_key_at_all_resolves_to_nothing() -> None:
    assert resolve(target(["chat", "workflow"]), None, None) == []
