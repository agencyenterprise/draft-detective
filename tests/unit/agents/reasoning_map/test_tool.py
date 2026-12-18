"""The mapper's check tool, used during drafting."""

from typing import Any
from unittest.mock import MagicMock

from deepagents.backends.utils import create_file_data, file_data_to_string
from langchain_core.tools import StructuredTool
from langgraph.types import Command

from lib.agents.reasoning_map.tool import MAP_JSON, MARKDOWN, check_reasoning_map
from tests.unit.agents.reasoning_map.map_fixture import (
    REPORT,
    REPORT_PATH,
    a_map,
    as_json,
)


def _update(result: object) -> dict[str, Any]:
    assert isinstance(result, Command) and isinstance(result.update, dict)
    return result.update


def _files(map_json: str, **more: str) -> dict[str, Any]:
    return {
        REPORT_PATH: create_file_data(REPORT),
        MAP_JSON: create_file_data(map_json),
        **{path: create_file_data(text) for path, text in more.items()},
    }


def _run_tool(files: dict[str, Any]) -> Command | str:
    runtime = MagicMock()
    runtime.state = {"files": files}
    runtime.tool_call_id = "call-1"
    assert isinstance(check_reasoning_map, StructuredTool) and check_reasoning_map.func
    return check_reasoning_map.func(runtime=runtime)


def test_the_tool_renders_a_sound_map() -> None:
    result = _run_tool(_files(as_json(a_map())))

    assert isinstance(result, Command)
    markdown = file_data_to_string(_update(result)["files"][MARKDOWN])
    assert "- **R1 (Recommendations).**" in markdown
    assert _update(result)["messages"][0].content.startswith("The map is sound.")


def test_the_tool_lists_problems_and_renders_nothing() -> None:
    broken = a_map()
    broken["claims"][0]["rests_on"] = ["F7"]
    result = _run_tool(_files(as_json(broken)))

    assert isinstance(result, str) and "C1: rests on F7" in result
