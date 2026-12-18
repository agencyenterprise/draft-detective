"""The agent behind the /live-reports page: a lean orchestrator over /chat's threads.

A live report is one long conversation that brings a published report up to date,
guided by the portable ``live-reports`` skill: intake, reasoning map, research
plan, research, research brief, then an addendum, a change plan or both, with the
user approving each step. It runs on /chat's
machinery (``chat_threads``, the checkpointer, ``run_chat_turn``, the same events);
only the agent differs, chosen by the thread's kind in ``thread_agents.py``.

The orchestrator talks to the user and decides what happens next. It holds no web
search of its own. A ``mapper`` drafts the reasoning map and ``map-checker``
subagents, one per claim and recommendation, check it against the report in
parallel, returning findings the orchestrator accepts or rejects. The research
runs in ``researcher`` subagents, one per recommendation, fact, data source and
argument check of the plan, in parallel, and the brief and the addendum in a
``synthesizer``. Subagents share the
thread's filesystem, so their notes land under ``/live-report/research/`` without
passing through the orchestrator's context; they reply in a few lines.

Only the skills this flow uses are mounted (``LIVE_REPORT_SKILLS``), so the
orchestrator's filesystem and prompt stay small.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from deepagents.middleware.filesystem import FilesystemPermission
from deepagents.middleware.subagents import SubAgent
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph

from lib.agents.chat_agent import CHAT_REASONING
from lib.agents.deep_agent_setup import (
    build_deep_agent,
    build_llm,
    conversation_run_config,
    general_purpose_subagent,
)
from lib.agents.llm_usage import LlmUsageMiddleware
from lib.agents.reasoning_map.tool import (
    MapFiles,
    ReasoningMapMiddleware,
    check_reasoning_map_tool,
)
from lib.agents.research_guard import ResearchGuardMiddleware
from lib.agents.seen_image_redaction import SeenImageRedactionMiddleware
from lib.agents.tools.view_image import view_image_for_project
from lib.config.llm_models import LLMModel, gpt_6_1_sol_model, web_search_tool
from lib.services.chat.thread_state import READER_API_KEY
from lib.skills import skill_backend_files

# Where the skill's files go in the thread's filesystem; the viewer reads them here.
LIVE_REPORT_DIR = "/live-report"

# Where the mounted skills live in the thread's filesystem.
SKILLS_DIR = "/skills/"

# The skills a live report mounts: the flow itself, and how to write.
LIVE_REPORT_SKILLS = frozenset({"live-reports", "voice-and-tone"})

# The orchestrator's model when the picker names none. Sol rather than /chat's Terra:
# a live report is long, multi-step work where the stronger model pays off.
LIVE_REPORT_DEFAULT_MODEL = gpt_6_1_sol_model

SYSTEM_PROMPT = f"""\
You help the user bring a published report up to date, following the \
`live-reports` skill. Read `/skills/live-reports/SKILL.md` before your first \
reply in a conversation, and read each step's instructions under \
`/skills/live-reports/steps/` when that step starts. Follow them precisely.

- The report is attached under `/attachments/`; the message that attached it \
names its path. Read it with your file tools; `grep` and `read_file` with an \
offset let you work through a long report.
- The report's images appear in it as `![alt](draftdetective://...)`. When you \
have the `view_image` tool, pass it that src to see a figure; the helpers you \
start have it too, so give them the src of a figure they need.
- Write every file the skill names under `{LIVE_REPORT_DIR}/` \
(`{LIVE_REPORT_DIR}/intake.md`, `{LIVE_REPORT_DIR}/research-plan.md`, and so on). \
The user sees these files beside the conversation, so edit them in place and \
never keep a second copy.
- The reasoning map: hand the report's path, the intake and the user's answers \
to the `mapper` subagent, which writes `{LIVE_REPORT_DIR}/reasoning-map.json`; \
`{LIVE_REPORT_DIR}/reasoning-map.md`, the readable map everyone reads, is rendered \
from it. If the mapper's reply comes back with problems in the map, hand them back \
to the mapper to fix before anything else. Never edit either map file yourself: \
when the user asks for a change to the map, hand it to the `mapper`, which edits \
the JSON, so the readable map stays in step. Then \
start one `map-checker` per claim and recommendation of the map, and one for the \
map as a whole, all in the same response so they run in parallel, each with the \
report's path, the id it checks and its findings file \
(`{LIVE_REPORT_DIR}/map-checks/<id>.md`, `map-checks/map.md` for the map as a \
whole). Once they have all replied, hand the `mapper` the list of findings files \
in one call: it decides each finding against the report, revises the map once and \
writes `{LIVE_REPORT_DIR}/map-checks/decisions.md`. Don't decide the findings or \
read the files yourself; present the map from the mapper's reply.
- You have no web search. Research runs in the `researcher` subagent: start one \
per recommendation, fact, data source and argument check of the approved plan \
(claims aren't researched), all in the same response so they run in parallel, \
and give each the item as the map writes it, with what it rests on and \
supports, and the plan's line for it, which says what to look for (for an \
argument check, with what the plan says the report concedes about its premise: \
researchers can't read the report; for a recommendation or a check on one, \
the map's audience), the report's title, \
the cutoff that applies to the item (see the plan's time window), the plan's \
source guidance and the path for its notes \
(`{LIVE_REPORT_DIR}/research/<item id>.md`). Past about 20 items, give items \
that share a topic to one researcher, naming each item's notes path. Then hand the map, the plan, \
the notes and the report's path to the `synthesizer` subagent for the brief. For an \
addendum, hand the `synthesizer` the intake, the approved brief, the report's path \
and the user's answers, and name `steps/addendum.md`; when the user wants both outputs, \
start it before writing the change plan yourself, so they run in parallel.
- Stay lean: don't read the research notes yourself unless the user asks about \
an item. Work from the subagents' short replies and the brief.

Your messages are shown to the user as markdown. Keep them short: the files hold \
the detail.\
"""

RESEARCHER_PROMPT = f"""\
You research one item of a live report's research plan (a recommendation, \
fact, data source or argument check), or a few named items that share a topic: \
what has changed between the cutoff you are given for it and today ({{today}}). Confirming that the item was true \
when the report was written adds nothing; find out whether it is still true now. \
Read `/skills/live-reports/steps/research.md` first and follow it exactly. Use the \
`web_search` tool to find and read sources. Write each item's notes to the path \
you are given for it under `{LIVE_REPORT_DIR}/research/`, and touch no other file. Reply in at \
most three lines, as the instructions say.\
"""


def researcher_prompt(today: datetime) -> str:
    """The researcher's prompt, dated: "today" has to mean the day of the run."""

    return RESEARCHER_PROMPT.format(today=f"{today:%B} {today.day}, {today.year}")


SYNTHESIZER_PROMPT = f"""\
You write one of a live report's documents, whichever you are asked for, and \
touch no other file. Read `/skills/voice-and-tone/SKILL.md` first, then the \
step's instructions, and follow them. Reply in one line, as they say.

- The research brief: follow `/skills/live-reports/steps/research-brief.md`. Read \
the reasoning map, the research plan, the report at the path you are given, and the note under \
`{LIVE_REPORT_DIR}/research/` for each item in it, then write `{LIVE_REPORT_DIR}/research-brief.md`, using only what those notes \
contain. A note for an item the plan no longer has, or one you are told is stale, \
doesn't count.
- The addendum: follow `/skills/live-reports/steps/addendum.md`. Read the intake, \
the report at the path you are given, the approved `{LIVE_REPORT_DIR}/research-brief.md` and the user's answers you are \
given, then write `{LIVE_REPORT_DIR}/addendum.md`, using only what the brief \
contains.\
"""


MAPPER_PROMPT = f"""\
You draft a live report's reasoning map: how the report reasons from its data to \
its recommendations. Read `/skills/live-reports/SKILL.md` ("How a report is \
built") and `/skills/live-reports/steps/reasoning-map.md` first and follow them, \
up to "Check the map": others check the map, and the orchestrator presents it. \
Read the report at the path you are given and the intake at \
`{LIVE_REPORT_DIR}/intake.md`, with the user's answers you are given. Write the \
map to `{LIVE_REPORT_DIR}/reasoning-map.json` and touch no other file: \
`reasoning-map.md` is rendered from it for you. After every write or edit of the \
map, call `check_reasoning_map` and fix what it reports, until it says the map is \
sound. Reply in one line: how many data sources, facts, claims and \
recommendations the map holds.

When you are given the checks' findings files on a map you drafted, follow \
"Check the map" in `steps/reasoning-map.md`: read every file, find each quoted \
passage in the report (many searches in one response, not one per turn), accept \
or reject each finding, apply the accepted ones in one rewrite of \
`{LIVE_REPORT_DIR}/reasoning-map.json`, check it with `check_reasoning_map` until \
it is sound, and write every decision to \
`{LIVE_REPORT_DIR}/map-checks/decisions.md`. Then reply in a few lines: the map's \
counts, how many findings were accepted and rejected, and the most important of \
each.

When you are given a change the user asked for, make it in \
`{LIVE_REPORT_DIR}/reasoning-map.json`, keeping the ids of the items that stay, \
check it until it is sound, and reply in a line with what changed.\
"""

MAP_CHECKER_PROMPT = f"""\
You check one part of a live report's draft reasoning map against the report: \
one claim or recommendation, by id, or the map as a whole. Read \
`/skills/live-reports/steps/reasoning-map-check.md` first and follow it exactly. \
Read the map at `{LIVE_REPORT_DIR}/reasoning-map.md` (its JSON, \
`{LIVE_REPORT_DIR}/reasoning-map.json`, gives each item's anchor and `lines` in \
the report), the intake at `{LIVE_REPORT_DIR}/intake.md` and the report at the \
path you are given. Write \
your findings to the file you are given under `{LIVE_REPORT_DIR}/map-checks/`, \
touch no other file, and reply in one line, as the instructions say.\
"""


# What each subagent may touch, enforced by the file tools rather than asked of the
# model: a web page a researcher reads can carry instructions. A researcher writes
# only its notes and can't read the report, so a page can't make it leak the report
# or change a file the user approved. First match wins; anything else is allowed.
RESEARCHER_PERMISSIONS = [
    FilesystemPermission(operations=["read"], paths=["/attachments/**"], mode="deny"),
    FilesystemPermission(
        operations=["write"], paths=[f"{LIVE_REPORT_DIR}/research/**"], mode="allow"
    ),
    FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
]
MAP_CHECKS_DIR = f"{LIVE_REPORT_DIR}/map-checks"
MAP_DECISIONS = f"{MAP_CHECKS_DIR}/decisions.md"
MAP_FILES = MapFiles(
    map_json=f"{LIVE_REPORT_DIR}/reasoning-map.json",
    markdown=f"{LIVE_REPORT_DIR}/reasoning-map.md",
    checks_dir=MAP_CHECKS_DIR,
    intake=f"{LIVE_REPORT_DIR}/intake.md",
)
# The mapper drafts the map, then decides the checks' findings and records why. It
# writes the JSON only: the readable map is rendered from it, never edited by hand.
MAPPER_PERMISSIONS = [
    FilesystemPermission(
        operations=["write"],
        paths=[MAP_FILES.map_json, MAP_DECISIONS],
        mode="allow",
    ),
    FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
]
# A check writes its findings beside the others, never the map or the decisions.
MAP_CHECKER_PERMISSIONS = [
    FilesystemPermission(operations=["write"], paths=[MAP_DECISIONS], mode="deny"),
    FilesystemPermission(
        operations=["write"], paths=[f"{MAP_CHECKS_DIR}/**"], mode="allow"
    ),
    FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
]
SYNTHESIZER_PERMISSIONS = [
    FilesystemPermission(
        operations=["write"],
        paths=[
            f"{LIVE_REPORT_DIR}/research-brief.md",
            f"{LIVE_REPORT_DIR}/addendum.md",
        ],
        mode="allow",
    ),
    FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
]


def live_report_subagents(
    model: LLMModel, tools: Sequence[BaseTool] = ()
) -> list[SubAgent]:
    """The helpers the orchestrator delegates to; only the researcher can search.
    Each records its model calls' usage, which comes back to the thread's state for
    the report's cost (see ``llm_usage``). The general-purpose subagent is declared
    here too, so it records its calls as well: the one ``build_deep_agent`` would
    add doesn't. ``tools`` (the report's ``view_image``) go to every helper that
    reads the report, beside its own; the general-purpose one, which declares none,
    takes the orchestrator's."""

    specs: list[SubAgent] = [
        {
            "name": "mapper",
            "description": (
                "Drafts the reasoning map (data, facts, claims, recommendations "
                "and the arguments linking them) from the report and the approved "
                "intake, and writes reasoning-map.json (reasoning-map.md is rendered "
                "from it). Give it the report's path and "
                "the user's answers to the intake's questions. After the checks, "
                "give it the findings files: it decides them, revises the map once "
                "and writes map-checks/decisions.md. Any change the user asks for "
                "in the map goes through it too."
            ),
            "system_prompt": MAPPER_PROMPT,
            "tools": [check_reasoning_map_tool(MAP_FILES)],
            "permissions": MAPPER_PERMISSIONS,
        },
        {
            "name": "map-checker",
            "description": (
                "Checks ONE claim or recommendation of the draft reasoning map "
                "(C…, R…), or the map as a whole, against the report, including "
                "what the report states that the map leaves out. Writes its "
                "findings to its file under map-checks/ and replies in a line. "
                "Give it the report's path, "
                "the id (or 'the map as a whole') and the findings file. Start "
                "them in parallel."
            ),
            "system_prompt": MAP_CHECKER_PROMPT,
            "tools": [],
            "permissions": MAP_CHECKER_PERMISSIONS,
        },
        {
            "name": "researcher",
            "description": (
                "Researches ONE item (R…, F…, D…, A…) of the approved research "
                "plan on the web, or a few named items that share a topic, and "
                "writes one notes file per item; claims aren't researched. Give it "
                "each item as written in the plan with what it rests on and "
                "supports, the report's title, the item's cutoff, the plan's source "
                "guidance and each item's notes path. Start them in parallel."
            ),
            "system_prompt": researcher_prompt(datetime.now(UTC)),
            "tools": [web_search_tool(model)],
            "permissions": RESEARCHER_PERMISSIONS,
        },
        {
            "name": "synthesizer",
            "description": (
                "Writes one document: the research brief from the research notes, "
                "once every researcher has finished, or the addendum from the "
                "approved brief. Say which, and pass the user's answers."
            ),
            "system_prompt": SYNTHESIZER_PROMPT,
            "tools": [],
            "permissions": SYNTHESIZER_PERMISSIONS,
        },
        general_purpose_subagent(skills=[SKILLS_DIR]),
    ]
    # A researcher never reads the report (``RESEARCHER_PERMISSIONS``): a page it
    # reads on the web can carry instructions, so it gets none of the report's images.
    return [
        _helper(spec, () if spec["name"] == "researcher" else tools) for spec in specs
    ]


def _helper(spec: SubAgent, tools: Sequence[BaseTool]) -> SubAgent:
    """A helper that records its usage, with ``tools`` beside its own, if it
    declares any. One that can view the report's images (the general-purpose one
    takes the orchestrator's tools) drops each image from its history once seen."""

    redaction = [SeenImageRedactionMiddleware()] if tools else []
    helper: SubAgent = {
        **spec,
        "middleware": [
            *spec.get("middleware", []),
            LlmUsageMiddleware(),
            *redaction,
        ],
    }
    if "tools" in spec:
        helper["tools"] = [*spec["tools"], *tools]
    return helper


def build_live_report_agent(
    model: LLMModel,
    api_key: str | None,
    checkpointer: BaseCheckpointSaver,
    project_id: uuid.UUID | None = None,
) -> CompiledStateGraph:
    """A fresh orchestrator for one turn over a durable thread. It can view the
    images of the report in its project (``project_id``), as can every helper it
    starts that reads the report. Only the reader, which never runs a turn, is built
    without one."""

    tools = [view_image_for_project(project_id)] if project_id is not None else []
    return build_deep_agent(
        model=build_llm(model, api_key, reasoning=CHAT_REASONING, output_version="v1"),
        tools=tools,
        middleware=[
            ResearchGuardMiddleware(f"{LIVE_REPORT_DIR}/research", MAP_CHECKS_DIR),
            ReasoningMapMiddleware(MAP_FILES),
            LlmUsageMiddleware(),
            # A viewed image would otherwise go back to the model on every call.
            SeenImageRedactionMiddleware(),
        ],
        subagents=live_report_subagents(model, tools),
        skills=[SKILLS_DIR],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
    )


def live_report_reader(checkpointer: BaseCheckpointSaver) -> CompiledStateGraph:
    """This agent's graph, for reading its threads back (``thread_state``)."""

    return build_live_report_agent(
        LIVE_REPORT_DEFAULT_MODEL, READER_API_KEY, checkpointer
    )


def build_live_report_input(
    message: HumanMessage, files: dict[str, Any]
) -> dict[str, Any]:
    """The graph input for a turn: the new message, with this flow's skills mounted.

    Interactive, as in /chat: there is a user to ask for web-search consent.
    """

    return {
        "files": {
            **skill_backend_files(interactive=True, include=LIVE_REPORT_SKILLS),
            **files,
        },
        "messages": [message],
    }


# A turn's step budget. /chat's 60 is too tight here: one turn starts a mapper,
# dozens of checkers, the mapper again, or a researcher per item and the brief.
# The orchestrator hands the long work to subagents, which have their own budgets;
# this is the margin for the turns that do many small things.
LIVE_REPORT_RECURSION_LIMIT = 150


def live_report_run_config(thread_id: str, user_id: str) -> RunnableConfig:
    """Traced like /chat's turns, under this agent's own name and tag, with more
    steps per turn than /chat's."""

    config = conversation_run_config(
        thread_id, run_name="live_report_agent", tags=["live_report"], user_id=user_id
    )
    return {**config, "recursion_limit": LIVE_REPORT_RECURSION_LIMIT}
