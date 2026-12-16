"""The reasoning map's tool and guard in a live report.

The mapper writes ``reasoning-map.json`` and calls ``check_reasoning_map``, which
checks it (``checks``) and, once it is sound, renders ``reasoning-map.md`` beside it.
The orchestrator's guard, ``ReasoningMapMiddleware``, wraps each call to the mapper:
when the mapper hands back a map, the guard checks it again (the mapper may not have
asked), writes it back with each item's lines, and renders the readable map. After the
first draft only, before any check has cited an id, it renumbers the items in the
report's order (``order``).
"""

import dataclasses
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from deepagents.backends.utils import (
    create_file_data,
    file_data_to_string,
    update_file_data,
)
from deepagents.middleware.filesystem import FilesystemState
from langchain.agents.middleware import AgentMiddleware
from langchain.tools import ToolRuntime, tool
from langchain.tools.tool_node import ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict

from lib.agents.reasoning_map.checks import check_map, parse_map, summary
from lib.agents.reasoning_map.order import in_report_order
from lib.agents.reasoning_map.render import render_map
from lib.agents.reasoning_map.schema import ReasoningMap
from lib.agents.subagent_files import TASK_TOOL, ToolResult

MAPPER = "mapper"


class MapFiles(BaseModel):
    """Where a live report keeps its map: the JSON the mapper writes, the readable
    map rendered from it, the folder the map's checks write to, and the intake a
    mapping pass starts from."""

    model_config = ConfigDict(frozen=True)

    map_json: str
    markdown: str
    checks_dir: str
    intake: str


def _text(files: Mapping[str, Any], path: str) -> str | None:
    data = files.get(path)
    return file_data_to_string(data) if data else None


def checked(
    files: Mapping[str, Any], where: MapFiles
) -> tuple[ReasoningMap | None, list[str]]:
    """The map in ``files``, with its lines filled in, and its problems."""

    text = _text(files, where.map_json)
    if text is None:
        return None, [f"There is no {where.map_json} yet: write the map there first."]
    reasoning_map, problems = parse_map(text)
    if reasoning_map is None:
        return None, problems
    return reasoning_map, check_map(reasoning_map, _text(files, reasoning_map.report))


def _counts(m: ReasoningMap) -> str:
    return (
        f"{len(m.data)} data sources, {len(m.facts)} facts, {len(m.claims)} claims "
        f"and {len(m.recommendations)} recommendations"
    )


def _written(files: Mapping[str, Any], path: str, content: str) -> Any:
    held = files.get(path)
    return update_file_data(held, content) if held else create_file_data(content)


def check_reasoning_map_tool(where: MapFiles) -> Any:
    @tool()
    def check_reasoning_map(
        runtime: ToolRuntime[Any, FilesystemState],
    ) -> Command | str:
        """Check reasoning-map.json against the report, and render the readable map.

        Checks the ids, the links between layers, and that every anchor is in the
        report word for word and every item's text quotes its anchor. Call it after
        every write or edit of the map, and fix what it reports until it says the map
        is sound. Only then is reasoning-map.md rendered from it.
        """

        files = runtime.state.get("files") or {}
        reasoning_map, problems = checked(files, where)
        if reasoning_map is None or problems:
            return summary(problems, lambda: "")
        rendered = render_map(reasoning_map)
        message = (
            f"The map is sound: {_counts(reasoning_map)}. Rendered {where.markdown}."
        )
        # An unchanged map keeps its file and its time, so later steps don't look stale.
        unchanged = _current(files, where.markdown, rendered, where.intake)
        written = (
            {}
            if unchanged
            else {where.markdown: _written(files, where.markdown, rendered)}
        )
        return Command(
            update={
                "files": written,
                "messages": [ToolMessage(message, tool_call_id=runtime.tool_call_id)],
            }
        )

    return check_reasoning_map


class ReasoningMapMiddleware(AgentMiddleware[Any, Any, Any]):
    """Checks, places and renders the map each time the mapper hands one back."""

    def __init__(self, where: MapFiles) -> None:
        super().__init__()
        self.where = where

    def wrap_tool_call(
        self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], ToolResult]
    ) -> ToolResult:
        return self.settle(request, handler(request))

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolResult]],
    ) -> ToolResult:
        return self.settle(request, await handler(request))

    def settle(self, request: ToolCallRequest, result: ToolResult) -> ToolResult:
        call = request.tool_call
        if call["name"] != TASK_TOOL or call["args"].get("subagent_type") != MAPPER:
            return result
        if not isinstance(result, Command) or not isinstance(result.update, Mapping):
            return result
        returned = result.update.get("files") or {}
        if self.where.map_json not in returned:
            return result
        held = (request.state or {}).get("files") or {}
        reasoning_map, problems = checked({**held, **returned}, self.where)
        if reasoning_map is None or problems:
            note = summary(problems, lambda: "") + "\nHand these to the mapper to fix."
            return _with_note(result, note)
        if self._first_draft(held):
            reasoning_map = in_report_order(reasoning_map)
        current = {**held, **returned}
        files = dict(returned)
        rendered = {
            self.where.map_json: reasoning_map.model_dump_json(
                indent=2, exclude_none=True
            ),
            self.where.markdown: render_map(reasoning_map),
        }
        for path, content in rendered.items():
            # Unchanged stays untouched: a rewrite would move the file's time, and the
            # page reads a later step as stale when an earlier file is newer.
            if not _current(current, path, content, self.where.intake):
                files[path] = _written(current, path, content)
        return dataclasses.replace(result, update={**result.update, "files": files})

    def _first_draft(self, held: Mapping[str, Any]) -> bool:
        """No check of this mapping pass written yet, so no finding or decision cites
        an id: ids can still change freely (a draft the mapper is still fixing
        included). A pass starts when the intake was last written, as on the page:
        checks older than that checked an earlier map."""

        since = _modified(held.get(self.where.intake))
        return not any(
            path.startswith(f"{self.where.checks_dir}/") and _modified(data) >= since
            for path, data in held.items()
        )


def _current(files: Mapping[str, Any], path: str, content: str, intake: str) -> bool:
    """Whether a rendered file already holds ``content`` and is newer than the intake.

    An unchanged file isn't written again, so its time doesn't move and later steps
    don't look stale. But after the intake is rewritten, a map that renders the same
    must be written anyway: the page reads a map older than its intake as stale."""

    return _text(files, path) == content and _modified(files.get(path)) >= _modified(
        files.get(intake)
    )


def _modified(data: Any) -> str:
    """A file's last write time, ISO 8601 in UTC, so times compare as text."""

    return (
        str((data or {}).get("modified_at") or "") if isinstance(data, Mapping) else ""
    )


def _with_note(result: Command, note: str) -> Command:
    update = dict(result.update) if isinstance(result.update, Mapping) else {}
    messages = list(update.get("messages") or [])
    if messages and isinstance(messages[-1], ToolMessage):
        last = messages[-1]
        messages[-1] = last.model_copy(update={"content": f"{last.content}\n\n{note}"})
    update["messages"] = messages
    return dataclasses.replace(result, update=update)
