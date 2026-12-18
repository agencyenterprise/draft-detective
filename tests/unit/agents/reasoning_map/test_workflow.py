"""Contracts between the independent mapper, checks and final review."""

import uuid
from typing import Any
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from lib.agents.reasoning_map.agent import TaskOutput, run_task
from lib.agents.reasoning_map.schema import ReasoningMap
from lib.agents.reasoning_map.tool import MAP_JSON, MARKDOWN
from lib.services.live_report_maps import intake_context
from lib.workflows.context import ContextSchema
from lib.workflows.models import WorkflowAbortedError
from lib.workflows.reasoning_map.failures import map_failure
from lib.workflows.reasoning_map.identity import verify_ids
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
    draft = TaskOutput(files={MAP_JSON: as_json(a_map())}, summary="")
    prior = validated(draft, REPORT, None)
    # The initial input lists F1 and F2 in reverse order. Replaying that input
    # after the first draft would swap them back.
    with pytest.raises(WorkflowAbortedError, match="renumbered"):
        validated(draft, REPORT, prior)


def test_rewording_cannot_hide_a_changed_id_at_the_same_anchor() -> None:
    prior = ReasoningMap.model_validate(a_map())
    revised = a_map()
    revised["claims"][0].update(
        text="Housing has become unaffordable for most renters [surveyed].", id="C2"
    )
    revised["recommendations"][0]["rests_on"] = ["C2"]
    with pytest.raises(WorkflowAbortedError, match="renumbered"):
        validated(
            TaskOutput(files={MAP_JSON: as_json(revised)}, summary=""), REPORT, prior
        )


def test_correcting_an_anchor_can_move_a_fact_to_a_shared_sentence() -> None:
    original = a_map()
    first, second = original["facts"]
    first["text"] = "Rents rose faster than wages"
    second["text"] = "in every region"
    second["anchor"] = "in every region we studied."
    prior = ReasoningMap.model_validate(original)
    second["anchor"] = first["anchor"]
    output = TaskOutput(files={MAP_JSON: as_json(original)}, summary="")
    assert [f.id for f in validated(output, REPORT, prior).facts] == ["F1", "F2"]


def test_rewording_a_fact_can_match_another_without_losing_its_anchor() -> None:
    prior = ReasoningMap.model_validate(a_map())
    revised = prior.model_copy(deep=True)
    revised.facts[1].text = revised.facts[0].text
    verify_ids(prior, revised)


def test_swap_anchors_without_renumbering_the_facts() -> None:
    prior = ReasoningMap.model_validate(a_map())
    revised = prior.model_copy(deep=True)
    first, second = revised.facts
    first.anchor, second.anchor = second.anchor, first.anchor
    verify_ids(prior, revised)


def test_existing_fact_can_move_to_a_deleted_facts_anchor() -> None:
    prior = ReasoningMap.model_validate(a_map())
    revised = prior.model_copy(deep=True)
    revised.facts[0].anchor = revised.facts.pop().anchor
    verify_ids(prior, revised)


def test_new_fact_can_use_an_anchor_vacated_by_a_surviving_fact() -> None:
    prior = ReasoningMap.model_validate(a_map())
    revised = prior.model_copy(deep=True)
    first, second = revised.facts
    revised.facts.append(
        first.model_copy(update={"id": "F3", "text": "A new assertion"})
    )
    first.anchor = second.anchor
    verify_ids(prior, revised)


def test_swapping_ids_of_two_facts_sharing_an_anchor_is_still_renumbering() -> None:
    prior = ReasoningMap.model_validate(a_map())
    prior.facts[0].anchor = prior.facts[1].anchor
    revised = prior.model_copy(deep=True)
    revised.facts[0].id, revised.facts[1].id = "F2", "F1"
    with pytest.raises(WorkflowAbortedError, match="renumbered"):
        verify_ids(prior, revised)


def test_unchanged_sibling_cannot_hide_a_renumbered_fact() -> None:
    prior = ReasoningMap.model_validate(a_map())
    prior.facts[1].anchor = prior.facts[0].anchor
    revised = prior.model_copy(deep=True)
    revised.facts[1].id = "F3"
    revised.facts[1].text = "In every region."
    with pytest.raises(WorkflowAbortedError, match="F2"):
        verify_ids(prior, revised)


def test_rewriting_and_moving_a_fact_can_share_an_unchanged_facts_source() -> None:
    prior = ReasoningMap.model_validate(a_map())
    revised = a_map()
    first, second = revised["facts"]
    first.update(text="38 percent of renters", anchor=second["anchor"])
    output = TaskOutput(files={MAP_JSON: as_json(revised)}, summary="")
    assert [f.id for f in validated(output, REPORT, prior).facts] == ["F1", "F2"]


@pytest.mark.parametrize("survivor", ["F1", "F2"])
def test_removing_either_duplicate_preserves_the_survivor(survivor: str) -> None:
    prior = ReasoningMap.model_validate(a_map())
    prior.facts[1] = prior.facts[0].model_copy(update={"id": "F2"})
    revised = prior.model_copy(deep=True)
    revised.facts = [item for item in revised.facts if item.id == survivor]
    revised.claims[0].rests_on = [survivor]
    verify_ids(prior, revised)
    revised.facts[0].id = "F3"
    with pytest.raises(WorkflowAbortedError, match="renumbered"):
        verify_ids(prior, revised)


def test_split_keeps_the_original_id_and_needs_a_fresh_id_for_the_new_part() -> None:
    prior = ReasoningMap.model_validate(a_map())
    revised = prior.model_copy(deep=True)
    original = revised.facts[0]
    original.text = "Rents rose faster than wages."
    extra = original.model_copy(update={"id": "F3", "text": "In every region."})
    revised.facts = [original, extra]
    verify_ids(prior, revised)
    extra.id = "F2"  # the other fact was deleted
    with pytest.raises(WorkflowAbortedError, match="renumbered"):
        verify_ids(prior, revised)
