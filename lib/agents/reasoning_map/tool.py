"""Feedback while drafting. The workflow validates again before publishing."""

from typing import Any

from deepagents.backends.utils import create_file_data, file_data_to_string
from deepagents.middleware.filesystem import FilesystemState
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from lib.agents.reasoning_map.checks import REPORT_PATH, check_map, parse_map, summary
from lib.agents.reasoning_map.render import render_map

MAP_JSON = "/reasoning-map.json"
MARKDOWN = "/reasoning-map.md"
DECISIONS = "/map-checks/decisions.md"


@tool
def check_reasoning_map(runtime: ToolRuntime[Any, FilesystemState]) -> Command | str:
    """Check IDs, links, anchors and quoted text, and render the readable map.

    Call after every change to reasoning-map.json. Fix every reported problem.
    """
    files = runtime.state.get("files") or {}
    if not files.get(MAP_JSON):
        return f"Write {MAP_JSON} first."
    m, problems = parse_map(file_data_to_string(files[MAP_JSON]))
    if m is not None:
        problems = check_map(m, file_data_to_string(files[REPORT_PATH]))
    if m is None or problems:
        return summary(problems, lambda: "")
    return Command(
        update={
            "files": {MARKDOWN: create_file_data(render_map(m))},
            "messages": [
                ToolMessage("The map is sound.", tool_call_id=runtime.tool_call_id)
            ],
        }
    )
