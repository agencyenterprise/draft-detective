"""The startup probe pings every model ID the deployment's agents and chats use."""

import importlib
import inspect
import json
import subprocess
import sys
from pathlib import Path

from lib.agents.chat_agent import CHAT_MODELS
from lib.agents.deep_agent_setup import DEFAULT_MODEL
from lib.agents.live_report_agent import LIVE_REPORT_DEFAULT_MODEL
from lib.config.llm_models import EMBEDDING_MODEL_LARGE, LLMModel
from lib.services.chat.title import TITLE_MODEL
from lib.services.llm_probe.targets import agent_classes, collect_targets

REPO_ROOT = Path(__file__).resolve().parents[4]


def _import_every_agent_module() -> None:
    for root in ("lib/agents", "lib/workflows"):
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            module = ".".join(path.relative_to(REPO_ROOT).with_suffix("").parts)
            importlib.import_module(module)


def test_every_model_id_appears_once() -> None:
    targets = collect_targets()
    ids = [t.model for t in targets]
    assert len(ids) == len(set(ids))

    by_id = {t.model: t for t in targets}
    expected = {o.model.name for o in CHAT_MODELS} | {
        DEFAULT_MODEL.name,
        LIVE_REPORT_DEFAULT_MODEL.name,
        TITLE_MODEL.name,
    }
    assert expected <= {t.model for t in targets if t.kind == "chat"}
    assert by_id[EMBEDDING_MODEL_LARGE].kind == "embedding"
    assert by_id[DEFAULT_MODEL.name].callers == ["chat", "workflow"]
    assert by_id[TITLE_MODEL.name].callers == ["chat"]


def test_every_concrete_agent_names_a_model_that_is_collected() -> None:
    """An agent whose model isn't an LLMModel attribute would be skipped silently."""
    _import_every_agent_module()
    collected = {t.model for t in collect_targets()}
    for cls in agent_classes():
        if inspect.isabstract(cls):
            continue
        model = getattr(cls, "model", None)
        assert isinstance(model, LLMModel), cls.__name__
        assert model.name in collected, cls.__name__


def test_the_registry_import_alone_loads_every_agent() -> None:
    """The probe relies on only the targets module: every agent module must be loaded
    by it (through the workflow registry), not by whatever else ran first."""
    _import_every_agent_module()
    every_agent = {f"{c.__module__}.{c.__qualname__}" for c in agent_classes()}

    script = (
        "import json\n"
        "from lib.services.llm_probe.targets import agent_classes\n"
        "print(json.dumps(sorted(f'{c.__module__}.{c.__qualname__}'"
        " for c in agent_classes())))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    loaded_by_registry = set(json.loads(out.stdout.strip().splitlines()[-1]))
    assert every_agent - loaded_by_registry == set()
