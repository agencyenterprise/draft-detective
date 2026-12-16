"""Judged criteria format Inspect's grading template, whatever fields it asks for."""

import re
from typing import cast

import pytest
from inspect_ai.model import Model
from inspect_ai.scorer._model import (  # type: ignore[attr-defined]
    DEFAULT_MODEL_GRADED_FACT_TEMPLATE,
)

from evals_inspectai.common.scorers import REQUIREMENT_TEMPLATE, grade_criteria


class RecordingGrader:
    """A grader that answers every prompt with one grade and keeps the prompts."""

    def __init__(self, grade: str) -> None:
        self.grade = grade
        self.prompts: list[str] = []

    async def generate(self, prompt: str) -> "RecordingGrader.Result":
        self.prompts.append(prompt)
        return self.Result(f"Reasoning.\n\nGRADE: {self.grade}")

    class Result:
        def __init__(self, completion: str) -> None:
            self.completion = completion


async def _grade(grader: RecordingGrader, template: str) -> dict[str, float]:
    score = await grade_criteria(
        grader=cast(Model, grader),
        keys=["voice", "evidence"],
        criteria={"voice": "Speaks as the author.", "evidence": "Cites the draft."},
        answer="The memo.",
        question="Write the memo.",
        template=template,
    )
    return cast(dict[str, float], score.value)


@pytest.mark.asyncio
async def test_default_template_is_graded_with_a_nonce_on_every_field() -> None:
    grader = RecordingGrader("C")

    values = await _grade(grader, DEFAULT_MODEL_GRADED_FACT_TEMPLATE)

    assert values == {"voice": 1.0, "evidence": 1.0}
    for prompt in grader.prompts:
        assert "{grader_nonce}" not in prompt
        nonces = set(re.findall(r"\[BEGIN SUBMISSION \((\w+)\)\]", prompt))
        assert len(nonces) == 1
        assert f"[END SUBMISSION ({nonces.pop()})]" in prompt


@pytest.mark.asyncio
async def test_a_template_without_a_nonce_still_formats() -> None:
    grader = RecordingGrader("P")

    values = await _grade(grader, REQUIREMENT_TEMPLATE)

    assert values == {"voice": 0.5, "evidence": 0.5}
    assert all(
        "Speaks as the author." in p or "Cites the draft." in p for p in grader.prompts
    )
