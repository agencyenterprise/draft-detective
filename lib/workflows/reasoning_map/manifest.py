"""Draft once, check independently, then adjudicate every check together."""

import uuid
from typing import TYPE_CHECKING, Any

from langchain_core.messages import ToolCall
from langgraph.graph import START, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy import select
from sqlmodel import col

from lib.agents.reasoning_map.agent import TaskOutput, run_task
from lib.agents.reasoning_map.checks import REPORT_PATH, check_map, parse_map
from lib.agents.reasoning_map.order import in_report_order
from lib.agents.reasoning_map.render import render_map
from lib.agents.reasoning_map.schema import ReasoningMap
from lib.agents.reasoning_map.tool import DECISIONS, MAP_JSON, MARKDOWN
from lib.config.database import get_async_db_session
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.workflows.context import ContextSchema
from lib.workflows.decorators import register_node
from lib.workflows.manifest import WorkflowManifest
from lib.workflows.models import DocumentIssue, WorkflowAbortedError, WorkflowRunType
from lib.workflows.reasoning_map.orchestrator import (
    dispatch,
    orchestrate,
    start_thread,
    task_reply,
)
from lib.workflows.reasoning_map.review import (
    finding_ids,
    review_instructions,
    verify_decisions,
)
from lib.workflows.reasoning_map.state import (
    MapResult,
    ReasoningMapConfig,
    ReasoningMapState,
    digest,
)

if TYPE_CHECKING:
    from lib.workflows.workflow_types import WorkflowState


async def parent_map(context: ContextSchema, parent_id: str) -> ReasoningMap:
    async with get_async_db_session() as session:
        result = await session.scalar(
            select(col(WorkflowRun.state_json)["result"]).where(
                col(WorkflowRun.id) == uuid.UUID(parent_id),
                col(WorkflowRun.project_id) == uuid.UUID(context.project_id),
                col(WorkflowRun.revision) == context.revision,
                col(WorkflowRun.type) == WorkflowRunType.REASONING_MAP,
                col(WorkflowRun.status) == WorkflowRunStatus.COMPLETED,
            )
        )
    return MapResult.model_validate(result).document_map


async def inputs_for(
    state: ReasoningMapState, context: ContextSchema
) -> dict[str, str]:
    doc = await context.file_artifacts_service.get_main_file(revision=context.revision)
    if not doc.markdown or digest(doc.markdown) != state.config.source_hash:
        raise WorkflowAbortedError("The source document changed. Generate a new map.")
    inputs = {
        REPORT_PATH: doc.markdown,
        "/context.json": state.config.context.model_dump_json(),
    }
    if state.draft:
        inputs[MAP_JSON] = state.draft.model_dump_json(indent=2, exclude_none=True)
        inputs[MARKDOWN] = render_map(state.draft)
    return inputs


def validated(
    output: TaskOutput, source: str, prior: ReasoningMap | None
) -> ReasoningMap:
    m, errors = parse_map(output.require(MAP_JSON))
    if m is not None:
        errors = check_map(m, source)
    if not m or errors:
        raise WorkflowAbortedError("Map validation failed. " + " ".join(errors[:3]))
    if prior is None:
        return in_report_order(m)
    for prefix, items in prior.layers().items():
        ids = {item.text: item.id for item in items}
        if any(ids.get(item.text, item.id) != item.id for item in m.layers()[prefix]):
            raise WorkflowAbortedError("A revision renumbered existing items.")
    return m


def task_record(call: ToolCall, output: TaskOutput, note: str = "") -> dict[str, Any]:
    text = f"{call['args']['target']}: {output.summary}\n{note}".strip()
    return {"usage": output.usage, "messages": [task_reply(call, text)]}


def rejected(
    state: ReasoningMapState,
    call: ToolCall,
    output: TaskOutput,
    error: WorkflowAbortedError,
) -> dict[str, Any]:
    # Give the coordinator one chance to send the specific problem back.
    target = call["args"]["target"]
    if any(
        m["type"] == "tool"
        and m["data"]["status"] == "error"
        and m["data"]["artifact"] == {"target": target}
        for m in state.messages
    ):
        raise error
    return {
        "usage": output.usage,
        "messages": [task_reply(call, f"{target}: {error}", failed=True)],
    }


@register_node("Draft reasoning map")
async def draft(
    task: dict[str, Any], runtime: Runtime[ContextSchema]
) -> dict[str, Any]:
    state, call = task["state"], task["call"]
    inputs = await inputs_for(state, runtime.context)
    parent = None
    request = "Draft /reasoning-map.json. Stop before the independent checks."
    if state.config.parent_id:
        parent = await parent_map(runtime.context, state.config.parent_id)
        inputs[MAP_JSON] = parent.model_dump_json(indent=2, exclude_none=True)
        request = (
            "Correct /reasoning-map.json as requested. Preserve IDs. Request: "
            + state.config.correction
        )
    output = await run_task(
        runtime.context,
        inputs,
        [MAP_JSON],
        request + "\n" + call["args"]["description"],
    )
    try:
        m = validated(output, inputs[REPORT_PATH], parent)
    except WorkflowAbortedError as error:
        return rejected(state, call, output, error)
    targets = ["map", *[i.id for i in [*m.claims, *m.recommendations]]]
    return {
        "draft": m,
        "targets": targets,
        **task_record(call, output, "Required checks: " + ", ".join(targets)),
    }


@register_node("Check reasoning map")
async def check(
    task: dict[str, Any], runtime: Runtime[ContextSchema]
) -> dict[str, Any]:
    state, call = task["state"], task["call"]
    target = call["args"]["target"]
    path = f"/map-checks/{target}.md"
    inputs = await inputs_for(state, runtime.context)
    subject = "the whole map" if target == "map" else target
    output = await run_task(
        runtime.context,
        inputs,
        [path],
        f"Follow /skills/reasoning-map/steps/reasoning-map-check.md for {subject}. "
        f"Read {MARKDOWN} and {MAP_JSON}. Write only {path}. Start it with "
        f"'{target}: no findings' or '{target}: N findings' followed by a numbered list starting at 1.\n"
        + call["args"]["description"],
    )
    try:
        finding_ids(target, output.require(path))
    except WorkflowAbortedError as error:
        return rejected(state, call, output, error)
    return {"findings": {target: output.require(path)}, **task_record(call, output)}


@register_node("Review findings and publish map")
async def publish(
    task: dict[str, Any], runtime: Runtime[ContextSchema]
) -> dict[str, Any]:
    state, call = task["state"], task["call"]
    if not state.draft or state.errors or set(state.findings) != set(state.targets):
        raise WorkflowAbortedError("Some checks did not finish. Retry the map.")
    inputs = await inputs_for(state, runtime.context)
    inputs.update({f"/map-checks/{k}.md": v for k, v in state.findings.items()})
    output = await run_task(
        runtime.context,
        inputs,
        [MAP_JSON, DECISIONS],
        review_instructions(state.findings) + "\n" + call["args"]["description"],
    )
    try:
        verify_decisions(state.findings, output.require(DECISIONS))
        m = validated(output, inputs[REPORT_PATH], state.draft)
    except WorkflowAbortedError as error:
        return rejected(state, call, output, error)
    result = MapResult(
        document_map=m,
        markdown=render_map(m),
        decisions=output.require(DECISIONS),
        summary=output.summary,
    )
    return {
        "result": result,
        **task_record(call, output, "Review passed. Present the final map."),
        "draft": None,
    }


class ReasoningMapManifest(WorkflowManifest[ReasoningMapState, ReasoningMapConfig]):
    name = "Reasoning Map"
    description = "Trace the document’s data, facts, claims and recommendations."
    required_dependencies = [WorkflowRunType.DOCUMENT_PROCESSING]
    auto_rerun_on_new_revision = False
    max_concurrency = 6

    def build_graph(self) -> StateGraph:
        graph = StateGraph(ReasoningMapState, context_schema=ContextSchema)
        graph.add_node("start_thread", start_thread)
        graph.add_node("orchestrate", orchestrate)
        graph.add_node("draft_map", draft)
        graph.add_node("check", check)
        graph.add_node("publish", publish)
        graph.add_edge(START, "start_thread")
        graph.add_edge("start_thread", "orchestrate")
        graph.add_conditional_edges("orchestrate", dispatch)
        for node in ("draft_map", "check", "publish"):
            graph.add_edge(node, "orchestrate")
        return graph  # type: ignore[return-value]

    def convert_state_to_issues(
        self, state: ReasoningMapState, other_states: list["WorkflowState"]
    ) -> list[DocumentIssue]:
        return []
