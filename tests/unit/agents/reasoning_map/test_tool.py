"""The mapper's check tool, and the orchestrator's guard on what the mapper hands back."""

import json
from typing import Any
from unittest.mock import MagicMock

from deepagents.backends.utils import create_file_data, file_data_to_string
from langchain.tools.tool_node import ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from lib.agents.reasoning_map.tool import (
    MapFiles,
    ReasoningMapMiddleware,
    check_reasoning_map_tool,
)
from lib.agents.subagent_files import ToolResult
from tests.unit.agents.reasoning_map.map_fixture import (
    REPORT,
    REPORT_PATH,
    a_map,
    as_json,
)

WHERE = MapFiles(
    map_json="/r/reasoning-map.json",
    markdown="/r/reasoning-map.md",
    checks_dir="/r/map-checks",
    intake="/r/intake.md",
)
GUARD = ReasoningMapMiddleware(WHERE)


def _update(result: object) -> dict[str, Any]:
    assert isinstance(result, Command) and isinstance(result.update, dict)
    return result.update


def _files(map_json: str, **more: str) -> dict[str, Any]:
    return {
        REPORT_PATH: create_file_data(REPORT),
        WHERE.map_json: create_file_data(map_json),
        **{path: create_file_data(text) for path, text in more.items()},
    }


def _run_tool(files: dict[str, Any]) -> Command | str:
    runtime = MagicMock()
    runtime.state = {"files": files}
    runtime.tool_call_id = "call-1"
    return check_reasoning_map_tool(WHERE).func(runtime=runtime)


def test_the_tool_renders_a_sound_map() -> None:
    result = _run_tool(_files(as_json(a_map())))

    assert isinstance(result, Command)
    markdown = file_data_to_string(_update(result)["files"][WHERE.markdown])
    assert "- **R1 (Recommendations; line 19).**" in markdown
    assert _update(result)["messages"][0].content.startswith(
        "The map is sound: 1 data sources, 2 facts"
    )


def test_the_tool_lists_problems_and_renders_nothing() -> None:
    broken = a_map()
    broken["claims"][0]["rests_on"] = ["F7"]
    result = _run_tool(_files(as_json(broken)))

    assert isinstance(result, str) and "C1: rests on F7" in result


def _mapper_call(
    held: dict[str, Any], returned: dict[str, Any], subagent: str = "mapper"
) -> ToolResult:
    request = ToolCallRequest(
        tool_call={
            "name": "task",
            "id": "t1",
            "args": {"subagent_type": subagent, "description": "Map it."},
        },  # type: ignore[typeddict-item]
        tool=None,
        state={"messages": [], "files": held},
        runtime=None,  # type: ignore[arg-type]
    )

    def handler(_: ToolCallRequest) -> Command:
        return Command(
            update={
                "files": returned,
                "messages": [ToolMessage("Mapped.", tool_call_id="t1")],
            }
        )

    return GUARD.wrap_tool_call(request, handler)


def _written_map(result: ToolResult) -> dict[str, Any]:
    assert isinstance(result, Command)
    return json.loads(file_data_to_string(_update(result)["files"][WHERE.map_json]))


def test_a_first_draft_is_renumbered_in_report_order_and_rendered() -> None:
    result = _mapper_call(
        {REPORT_PATH: create_file_data(REPORT)},
        {WHERE.map_json: create_file_data(as_json(a_map()))},
    )

    written = _written_map(result)
    assert [f["text"][:6] for f in written["facts"]] == ["In the", "Rents "]
    assert written["facts"][0]["lines"] == {"start": 9, "end": 10}
    assert isinstance(result, Command)
    assert "- **F1 (Findings; lines 9–10).** In the 2024 survey" in file_data_to_string(
        _update(result)["files"][WHERE.markdown]
    )


def test_after_the_checks_the_ids_stay_as_the_mapper_left_them() -> None:
    held = {
        REPORT_PATH: create_file_data(REPORT),
        "/r/map-checks/C1.md": create_file_data("C1: no findings"),
    }
    written = _written_map(
        _mapper_call(held, {WHERE.map_json: create_file_data(as_json(a_map()))})
    )

    assert [f["text"][:6] for f in written["facts"]] == ["Rents ", "In the"]


def test_a_map_with_problems_goes_back_to_the_orchestrator() -> None:
    broken = a_map()
    broken["recommendations"][0]["anchor"] = "States must act."
    result = _mapper_call(
        {REPORT_PATH: create_file_data(REPORT)},
        {WHERE.map_json: create_file_data(as_json(broken))},
    )

    assert isinstance(result, Command)
    assert WHERE.markdown not in _update(result)["files"]
    note = _update(result)["messages"][-1].content
    assert note.startswith("Mapped.") and "R1: its anchor isn't in the report" in note
    assert note.endswith("Hand these to the mapper to fix.")


def test_other_subagents_and_calls_without_a_map_pass_through() -> None:
    returned = {WHERE.map_json: create_file_data(as_json(a_map()))}
    untouched = _mapper_call({}, returned, subagent="map-checker")
    assert isinstance(untouched, Command) and _update(untouched)["files"] == returned

    nothing = _mapper_call({}, {"/r/map-checks/decisions.md": create_file_data("…")})
    assert (
        isinstance(nothing, Command) and WHERE.markdown not in _update(nothing)["files"]
    )


def _file(text: str, when: str) -> dict[str, Any]:
    return {**create_file_data(text), "modified_at": when}


def test_checks_from_an_earlier_pass_dont_stop_a_new_draft_being_renumbered() -> None:
    held = {
        REPORT_PATH: create_file_data(REPORT),
        "/r/map-checks/C1.md": _file("C1: no findings", "2026-12-01T00:00:00+00:00"),
        "/r/intake.md": _file("# Intake", "2026-12-02T00:00:00+00:00"),
    }
    written = _written_map(
        _mapper_call(held, {WHERE.map_json: create_file_data(as_json(a_map()))})
    )

    assert [f["text"][:6] for f in written["facts"]] == ["In the", "Rents "]


def test_an_unchanged_map_is_not_rewritten() -> None:
    first = _mapper_call(
        {REPORT_PATH: create_file_data(REPORT)},
        {WHERE.map_json: create_file_data(as_json(a_map()))},
    )
    settled = _update(first)["files"]
    held = {REPORT_PATH: create_file_data(REPORT), **settled}
    # The mapper writes only its decisions; the task hands back the map it inherited.
    again = _mapper_call(
        held, {**settled, "/r/map-checks/decisions.md": create_file_data("…")}
    )

    files = _update(again)["files"]
    assert files[WHERE.map_json] is settled[WHERE.map_json]
    assert files[WHERE.markdown] is settled[WHERE.markdown]


def test_the_tool_leaves_an_unchanged_readable_map_alone() -> None:
    first = _run_tool(_files(as_json(a_map())))
    markdown = _update(first)["files"][WHERE.markdown]
    again = _run_tool({**_files(as_json(a_map())), WHERE.markdown: markdown})

    assert _update(again)["files"] == {}
    assert _update(again)["messages"][0].content.startswith("The map is sound")


def test_a_map_older_than_a_rewritten_intake_is_written_again() -> None:
    first = _run_tool(_files(as_json(a_map())))
    markdown = _update(first)["files"][WHERE.markdown]
    stale = {**markdown, "modified_at": "2026-12-01T00:00:00+00:00"}
    intake = _file("# Intake", "2026-12-02T00:00:00+00:00")
    again = _run_tool(
        {**_files(as_json(a_map())), WHERE.markdown: stale, WHERE.intake: intake}
    )

    rewritten = _update(again)["files"][WHERE.markdown]
    assert file_data_to_string(rewritten) == file_data_to_string(markdown)
    assert rewritten["modified_at"] > intake["modified_at"]
