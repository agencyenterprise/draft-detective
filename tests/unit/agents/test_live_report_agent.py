"""The live-report orchestrator's construction, and how threads pick their agent.

Pins what keeps the orchestrator lean: no web search of its own, research and the
brief delegated to subagents (only the researcher searches), only this flow's
skills mounted, and every step file the prompts send the agents to on disk.
"""

import re
import uuid
from datetime import UTC, datetime
from functools import partial
from typing import Any
from unittest.mock import patch

from deepagents.middleware.filesystem import _check_fs_permission
from langchain_core.messages import HumanMessage

from lib.agents import chat_agent, live_report_agent
from lib.agents.chat_agent import CHAT_REASONING, resolve_chat_model
from lib.agents.live_report_agent import (
    LIVE_REPORT_SKILLS,
    RESEARCHER_PERMISSIONS,
    RESEARCHER_PROMPT,
    SYNTHESIZER_PERMISSIONS,
    SYNTHESIZER_PROMPT,
    SYSTEM_PROMPT,
    build_live_report_agent,
    build_live_report_input,
    live_report_run_config,
    researcher_prompt,
)
from lib.agents.llm_usage import LlmUsageMiddleware
from lib.agents.seen_image_redaction import SeenImageRedactionMiddleware
from lib.agents.thread_agents import thread_agent
from lib.models.chat_thread import ChatThreadKind
from lib.skills import _SKILLS_DIR, INTERACTIVE_ONLY_START


def _build(project_id: uuid.UUID | None = None) -> dict[str, Any]:
    with (
        patch.object(live_report_agent, "build_llm", return_value="llm") as build_llm,
        patch.object(
            live_report_agent, "build_deep_agent", return_value="graph"
        ) as create,
    ):
        graph = build_live_report_agent(
            resolve_chat_model("gpt-6.1-sol"),
            "sk-user",
            "saver",  # type: ignore[arg-type]
            project_id=project_id,
        )
    assert graph == "graph"
    assert build_llm.call_args.kwargs == {
        "reasoning": CHAT_REASONING,
        "output_version": "v1",
    }
    return dict(create.call_args.kwargs)


class TestBuild:
    def test_the_orchestrator_has_no_web_search_of_its_own(self) -> None:
        kwargs = _build()
        assert kwargs["tools"] == []
        assert kwargs["checkpointer"] == "saver"
        assert kwargs["system_prompt"] == SYSTEM_PROMPT

    def test_orchestrator_can_refine_outputs_but_cannot_change_the_approved_map(
        self,
    ) -> None:
        rules = _build()["permissions"]
        for name in ("research-brief.md", "addendum.md"):
            assert (
                _check_fs_permission(rules, "write", "/live-report/" + name) == "allow"
            )
        for name in ("reasoning-map.json", "reasoning-map.md", "author-answers.json"):
            assert (
                _check_fs_permission(rules, "write", "/live-report/" + name) == "deny"
            )
        assert _check_fs_permission(rules, "write", "/report-map.json") == "deny"

    def test_only_the_researcher_searches(self) -> None:
        subagents = {s["name"]: s for s in _build()["subagents"]}
        assert set(subagents) == {
            "researcher",
            "synthesizer",
            "general-purpose",
        }
        assert subagents["researcher"]["tools"] == [{"type": "web_search"}]
        assert subagents["synthesizer"]["tools"] == []

    def test_every_subagent_records_its_model_calls_for_the_cost(self) -> None:
        # The general-purpose one included: build_deep_agent's own would not record.
        for spec in _build()["subagents"]:
            kinds = [type(m) for m in spec["middleware"]]
            assert kinds.count(LlmUsageMiddleware) == 1, spec["name"]

    def test_the_input_mounts_only_this_flows_skills_with_consent_kept(self) -> None:
        message = HumanMessage(content="Update this report")
        agent_input = build_live_report_input(
            message, {"/attachments/r.md": {"content": ["x"]}}
        )
        assert agent_input["messages"] == [message]
        files = agent_input["files"]
        assert files["/attachments/r.md"] == {"content": ["x"]}
        skills = {p.split("/")[2] for p in files if p.startswith("/skills/")}
        assert skills == set(LIVE_REPORT_SKILLS)
        skill = str(files["/skills/live-reports/SKILL.md"]["content"])
        assert "consent" in skill.lower()
        assert INTERACTIVE_ONLY_START not in skill

    def test_every_skill_file_the_prompts_name_exists(self) -> None:
        prompts = SYSTEM_PROMPT + RESEARCHER_PROMPT + SYNTHESIZER_PROMPT
        named = set(re.findall(r"/skills/([\w./-]+\.md)", prompts))
        assert named, "the prompts should send the agents to the skill's files"
        for path in named:
            assert (_SKILLS_DIR / path).is_file(), path

    def test_the_researcher_knows_today_and_looks_after_the_cutoff(self) -> None:
        prompt = researcher_prompt(datetime(2026, 11, 6, tzinfo=UTC))
        assert "today (November 6, 2026)" in prompt
        assert "still true now" in prompt

    def test_turns_are_traced_under_their_own_name(self) -> None:
        config = live_report_run_config(thread_id="t-1", user_id="u-1")
        assert config["configurable"] == {"thread_id": "t-1"}
        assert config["run_name"] == "live_report_agent"
        # More steps than /chat's turns: one turn runs many researchers.
        assert config["recursion_limit"] == 150
        assert config["metadata"]["langfuse_tags"] == ["live_report"]


class TestReportImages:
    """A live report kept in a project can see the report's images, as can every
    helper that reads the report; the researcher, which never does, can't."""

    PROJECT_ID = uuid.uuid4()

    @staticmethod
    def _names(tools: list[Any]) -> list[str]:
        return [t.name if hasattr(t, "name") else t["type"] for t in tools]

    def test_the_orchestrator_and_the_report_readers_view_its_images(self) -> None:
        kwargs = _build(self.PROJECT_ID)
        subagents = {s["name"]: s for s in kwargs["subagents"]}
        assert self._names(kwargs["tools"]) == ["view_image"]
        assert self._names(subagents["synthesizer"]["tools"]) == ["view_image"]
        assert self._names(subagents["researcher"]["tools"]) == ["web_search"]
        # It declares no tools of its own, so it takes the orchestrator's.
        assert "tools" not in subagents["general-purpose"]

        # Each that can view an image drops it from its history once seen.
        def redacts(middleware: list[Any]) -> bool:
            return any(isinstance(m, SeenImageRedactionMiddleware) for m in middleware)

        assert redacts(kwargs["middleware"])
        for name in ("synthesizer", "general-purpose"):
            assert redacts(subagents[name]["middleware"]), name
        assert not redacts(subagents["researcher"]["middleware"])

    def test_a_turn_builds_the_agent_for_its_threads_project(self) -> None:
        live = thread_agent(ChatThreadKind.LIVE_REPORT)
        chat = thread_agent(ChatThreadKind.CHAT)
        bound = live.builder(self.PROJECT_ID)
        assert isinstance(bound, partial)
        assert bound.func is build_live_report_agent
        assert bound.keywords == {"project_id": self.PROJECT_ID}
        # /chat threads have no project to bind.
        assert chat.builder(self.PROJECT_ID) is chat_agent.build_chat_agent


class TestThreadAgents:
    def test_each_kind_reads_and_runs_through_its_own_agent(self) -> None:
        chat = thread_agent(ChatThreadKind.CHAT)
        live = thread_agent("live_report")
        assert chat.reader is chat_agent.chat_reader
        assert chat.build_agent is chat_agent.build_chat_agent
        assert live.reader is live_report_agent.live_report_reader
        assert (live.build_agent, live.build_input, live.run_config) == (
            build_live_report_agent,
            build_live_report_input,
            live_report_run_config,
        )


class TestWhatSubagentsMayTouch:
    """Enforced by the file tools: a page a researcher reads can carry instructions."""

    def test_a_researcher_writes_only_its_notes_and_never_reads_the_report(
        self,
    ) -> None:
        def check(operation: Any, path: str) -> str:
            return _check_fs_permission(RESEARCHER_PERMISSIONS, operation, path)

        assert check("write", "/live-report/research/F1.md") == "allow"
        assert check("write", "/live-report/research-plan.md") == "deny"
        assert check("write", "/live-report/research-brief.md") == "deny"
        assert check("read", "/attachments/report.md") == "deny"
        assert check("read", "/skills/live-reports/steps/research.md") == "allow"

    def test_the_synthesizer_writes_only_the_brief_and_the_addendum(self) -> None:
        def check(path: str) -> str:
            return _check_fs_permission(SYNTHESIZER_PERMISSIONS, "write", path)

        assert check("/live-report/research-brief.md") == "allow"
        assert check("/live-report/addendum.md") == "allow"
        assert check("/live-report/research-plan.md") == "deny"
        assert check("/live-report/research/F1.md") == "deny"
        # It reads the report: the brief and the addendum need it.
        assert (
            _check_fs_permission(SYNTHESIZER_PERMISSIONS, "read", "/attachments/r.md")
            == "allow"
        )

    def test_each_subagent_carries_its_rules(self) -> None:
        specs = {
            s["name"]: s
            for s in live_report_agent.live_report_subagents(
                resolve_chat_model("gpt-6.1-sol")
            )
        }
        assert specs["researcher"]["permissions"] is RESEARCHER_PERMISSIONS
        assert specs["synthesizer"]["permissions"] is SYNTHESIZER_PERMISSIONS
