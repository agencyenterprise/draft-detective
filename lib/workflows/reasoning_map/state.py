"""A version is a run. Only the final node publishes a checked result."""

from hashlib import sha256
from operator import add, or_
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from lib.agents.reasoning_map.schema import ReasoningMap
from lib.config.llm_models import gpt_6_1_sol_model
from lib.workflows.models import BaseWorkflowConfig, BaseWorkflowState, WorkflowRunType


def digest(text: str) -> str:
    return sha256(text.encode()).hexdigest()


class MapContext(BaseModel):
    scope: str = "Document body, excluding front matter, references and appendices."
    audience: str = "Infer from the document."
    answers: dict[str, str] = Field(default_factory=dict)


class ReasoningMapConfig(BaseWorkflowConfig):
    type: Literal[WorkflowRunType.REASONING_MAP] = WorkflowRunType.REASONING_MAP
    context: MapContext = Field(default_factory=MapContext)
    source_hash: str = ""
    version: int = 1
    mapping_model: str = gpt_6_1_sol_model.model_name
    parent_id: str | None = None
    correction: str = ""
    report_thread_id: str | None = None


class MapResult(BaseModel):
    document_map: ReasoningMap
    markdown: str
    decisions: str
    summary: str


class ReasoningMapState(BaseWorkflowState):
    type: Literal[WorkflowRunType.REASONING_MAP] = WorkflowRunType.REASONING_MAP
    config: ReasoningMapConfig
    draft: ReasoningMap | None = None
    targets: list[str] = Field(default_factory=list)
    findings: Annotated[dict[str, str], or_] = Field(default_factory=dict)
    # Native LangChain messages (including tool-call IDs) for this run's thread.
    messages: Annotated[list[dict[str, Any]], add] = Field(default_factory=list)
    usage: Annotated[list[dict[str, Any]], add] = Field(default_factory=list)
    result: MapResult | None = None
