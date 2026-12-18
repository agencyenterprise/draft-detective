"""Contracts between the independent mapper, checks and final review."""

import uuid
from typing import Any
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from lib.agents.reasoning_map.agent import TaskOutput, run_task
from lib.agents.reasoning_map.tool import MAP_JSON, MARKDOWN
from lib.services.live_report_maps import intake_context
from lib.workflows.context import ContextSchema
from lib.workflows.models import WorkflowAbortedError
from lib.workflows.reasoning_map.failures import map_failure
from lib.workflows.reasoning_map.manifest import validated
from lib.workflows.reasoning_map.review import verify_decisions
from lib.workflows.reasoning_map.state import MapContext
from tests.unit.agents.reasoning_map.map_fixture import (
    REPORT,
    REPORT_PATH,
    a_map,
    as_json,
)


class FakeMapper(GenericFakeChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeMapper":
        return self


@pytest.mark.asyncio
async def test_mapping_agent_writes_and_checks_its_own_file() -> None:
    write = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "write_file",
                "args": {"file_path": MAP_JSON, "content": as_json(a_map())},
                "id": "write",
            }
        ],
    )
    check = AIMessage(
        content="",
        tool_calls=[{"name": "check_reasoning_map", "args": {}, "id": "check"}],
    )
    model = FakeMapper(messages=iter([write, check, AIMessage(content="Done")]))
    ctx = ContextSchema.model_construct(project_id=str(uuid.uuid4()))
    with patch(
        "lib.agents.deep_agent_setup.init_agent_chat_model", return_value=model
    ) as init:
        result = await run_task(
            ctx, {REPORT_PATH: REPORT}, [MAP_JSON, MARKDOWN], "Draft the map."
        )
    assert init.call_args.kwargs["timeout"] == 300
    assert init.call_args.kwargs["max_retries"] == 1
    assert result.summary == "Done"
    assert "R1" in result.require(MARKDOWN)
    assert validated(result, REPORT, None).claims[0].id == "C1"


def test_historical_failures_identify_the_stage_and_preserve_validation_errors() -> (
    None
):
    assert (
        map_failure("draft", "OpenAITimeoutError")
        == "Drafting the map failed because the model request timed out."
    )
    assert (
        map_failure("publish", "OpenAITimeoutError")
        == "The final review failed because the model request timed out."
    )
    assert map_failure("global", "WorkflowAbortedError") is None
    assert map_failure(None, None) is None


def test_intake_default_matches_project_but_custom_inputs_do_not() -> None:
    default = "## In scope\n- All body sections\n## Out of scope\nFront matter, references and appendices."
    assert intake_context(default, {}) == MapContext()
    assert intake_context(default + "\n## Audience\nStates", {}) != MapContext()
    assert intake_context(default, {"Who?": "States"}) != MapContext()
    assert (
        intake_context(default.replace("All body sections", "Findings"), {})
        != MapContext()
    )
    with pytest.raises(HTTPException, match="duplicate"):
        intake_context(default + "\n## In scope\nOther", {})


def test_review_must_cover_every_finding_once() -> None:
    findings = {"map": "Map: 1 finding\n1. C1 — scope", "R1": "R1: no findings"}
    decision = "map#1: rejected — scope is explicit"
    verify_decisions(findings, decision)
    for invalid in [
        "No findings",
        "R1#1: accepted — changed",
        decision + "\n" + decision,
    ]:
        with pytest.raises(WorkflowAbortedError):
            verify_decisions(findings, invalid)
    with pytest.raises(WorkflowAbortedError):
        verify_decisions({"C1": "C1: 2 findings\n1. Missing fact"}, "No findings")


def test_corrections_cannot_renumber_surviving_items() -> None:
    draft = TaskOutput(files={MAP_JSON: as_json(a_map())}, summary="", usage=[])
    prior = validated(draft, REPORT, None)
    # The initial input lists F1 and F2 in reverse order. Replaying that input
    # after the first draft would swap them back.
    with pytest.raises(WorkflowAbortedError, match="renumbered"):
        validated(draft, REPORT, prior)
