"""Manifest for About This (GER) workflow."""

from langgraph.graph import StateGraph

from lib.workflows.about_this_ger.graph import build_about_this_ger_graph
from lib.workflows.about_this_ger.state import (
    AboutThisGerConfig,
    AboutThisGerState,
)
from lib.workflows.manifest import WorkflowManifest
from lib.workflows.models import DocumentIssue, WorkflowRunType
from lib.workflows.simple_deep_agent.agent_types import issues_from_agent_result
from lib.workflows.workflow_types import WorkflowState


class AboutThisGerManifest(WorkflowManifest[AboutThisGerState, AboutThisGerConfig]):
    """Checks the preface and the author biographies with two validator agents.

    Not offered in the assessment picker: Structural Checks (GER) runs these
    rules and replaces it there (see ``lib/workflows/categories.py``). It stays
    registered, so existing runs still render and the API, MCP and eval suite
    can still start it by type.
    """

    name = "About This (GER)"
    description = "Does the preface meet publication requirements? Checks that required elements are present: publication context, objectives, audience, funding, author bios."

    needs_web_search = False
    required_dependencies = [WorkflowRunType.DOCUMENT_PROCESSING]
    is_experimental = False

    def build_graph(self) -> StateGraph:
        return build_about_this_ger_graph()

    def convert_state_to_issues(
        self, state: AboutThisGerState, other_states: list[WorkflowState]
    ) -> list[DocumentIssue]:
        issues: list[DocumentIssue] = []

        if state.preface_result is not None:
            issues.extend(issues_from_agent_result(state.preface_result, self.type))

        if state.authors_result is not None:
            issues.extend(issues_from_agent_result(state.authors_result, self.type))

        return issues
