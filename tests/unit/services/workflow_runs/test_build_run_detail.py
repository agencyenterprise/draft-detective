"""`build_workflow_run_detail`: the run, its state and its cost, as
`GET /api/workflows/{id}` and the MCP run tool return them.

The cost is priced from the usage the transcript carries, so leaving the
transcript or the state out of the response must not leave the cost out too.
"""

import uuid
from datetime import UTC, datetime

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus, WorkflowRunType
from lib.services.workflow_runs.service import (
    WorkflowStateStatus,
    build_workflow_run_detail,
)
from lib.workflows.simple_deep_agent.state import (
    SimpleDeepAgentConfig,
    SimpleDeepAgentState,
)

RUN_TYPE = WorkflowRunType.RECOMMENDATION_CHECK
PRICED_MODEL = "gpt-6.1-terra"


def _run(state_json: dict | None) -> WorkflowRun:
    return WorkflowRun(
        id=uuid.uuid4(),
        langgraph_thread_id=str(uuid.uuid4()),
        project_id=uuid.uuid4(),
        type=RUN_TYPE,
        status=WorkflowRunStatus.COMPLETED,
        state_json=state_json,
        created_at=datetime.now(UTC),
        last_updated_at=datetime.now(UTC),
    )


def _state_with_a_priced_call() -> dict:
    return SimpleDeepAgentState(
        type=RUN_TYPE,
        config=SimpleDeepAgentConfig(type=RUN_TYPE, project_id=str(uuid.uuid4())),
        messages=[
            HumanMessage(content="Check the recommendations."),
            AIMessage(
                content="Done.",
                response_metadata={"model_name": PRICED_MODEL},
                usage_metadata={
                    "input_tokens": 10_000,
                    "output_tokens": 2_000,
                    "total_tokens": 12_000,
                },
            ),
        ],
    ).model_dump(mode="json")


@pytest.mark.asyncio
async def test_cost_is_the_same_whatever_the_response_leaves_out():
    run = _run(_state_with_a_priced_call())

    full = await build_workflow_run_detail(run)
    without_messages = await build_workflow_run_detail(run, include_messages=False)
    without_state = await build_workflow_run_detail(run, include_state=False)

    assert full.cost is not None and full.cost.total_cost_usd > 0
    assert isinstance(without_messages.state, SimpleDeepAgentState)
    assert without_messages.state.messages == []
    assert without_messages.cost == full.cost
    assert without_state.state is None
    assert without_state.cost == full.cost


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state_json", "status"),
    [
        (None, WorkflowStateStatus.ABSENT),
        (
            {"type": RUN_TYPE.value, "unexpected": True},
            WorkflowStateStatus.SCHEMA_MISMATCH,
        ),
    ],
)
async def test_a_run_without_a_usable_state_says_why_and_has_no_cost(
    state_json, status
):
    detail = await build_workflow_run_detail(_run(state_json))

    assert detail.state is None
    assert detail.state_status == status
    assert detail.cost is None
