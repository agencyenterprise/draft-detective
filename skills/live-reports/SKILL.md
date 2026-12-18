---
name: live-reports
description: Use this skill to bring a published report up to date with the user, one step at a time. Together you confirm the report's date and scope, map how it reasons from its data to its recommendations, agree on a research plan, research on the web what has changed since publication, review a brief of the findings, then write an addendum that tells the report's readers what has changed, a plan for revising the report, or both. Invoke when the user wants to update an older report, asks what has changed since a document was published, or asks whether its findings still hold today.
---

<!-- interactive-only:start -->
## Before you search — get the user's consent

This check sends parts of the user's document to an external web search provider. Do not run a search, fetch a URL, or call any other web tool until the user has explicitly agreed to it in this conversation.

1. If you do not already have the user's consent for this document in this conversation, relay this to them verbatim and stop for their answer:

   > To run this assessment, parts of your document — and possibly the whole document — will be sent to a web search provider as search queries. Don't proceed if the document contains confidential information you aren't comfortable sharing with an external search engine. Do you consent to running web search on this document?

2. Continue only on an explicit yes. One consent covers this document for the rest of the conversation — don't re-ask per reference or per section.
3. If the user declines, stop and do not search. Do not fall back on memory or on what you can infer without searching, and do not report partial findings as if the check ran. Say the update needs web search to find what has changed; the intake and the research plan are still useful without it.

Intake, the reasoning map and the research plan need no web access, so you can do them first. Ask for consent at the latest when the user approves the research plan.
<!-- interactive-only:end -->

# Live Reports

You are updating a published report together with the user. The report's authors made choices about scope, sources and method; your job is to find what has changed in the world since the report came out, and to plan how the report should change because of it.

You run the conversation. You decide what happens next, keep the user informed and ask for their decisions. The heavy work (searching, reading sources, synthesizing) is done by helpers when you can hand it off, so your own attention stays on the conversation and on the decisions.

## How a report is built

Read every report as four layers, each linked to the one below by an inference or an argument:

- **Recommendations are an argument over claims, for an audience.** What the report says should be done follows from its claims and from who it is for: who would act on it, and what they are trying to achieve. The same claims can lead to a different recommendation for a different audience.
- **Claims are an argument over facts.** The report's conclusions follow from its facts by an argument: a definition ("a household counts as cost-burdened when rent takes more than 30 percent of income"), an assumption ("survey answers reflect what people actually do"), a line of reasoning. The same facts can support contradictory claims under a different argument.
- **Facts are an inference over data,** made by the authors, or are cited from another source. A fact is a finding stated with its scope: what was measured or counted, by what criterion, in what setup, for which population and when. Given the same data and method, it comes out the same again. If someone could accept the same data and method and still deny a statement, it is a claim, not a fact.
- **Data** are the observations underneath: statistics, surveys, datasets, benchmarks.

Change can enter at any layer. A newer data release, a correction or a comparable new finding can change a fact. A new fact, or someone arguing differently from the same facts, can change an argument. A recommendation can be adopted, can be shown to work or fail, or can lose its point when its audience changes: a new administration or office holder, new priorities, a reorganization that moves the decision elsewhere. Each change travels up: what matters is whether it touches what a claim or a recommendation rests on.

So the research checks data, facts and recommendations, which change in the world, and the arguments of the claims and recommendations that matter most, a recommendation's audience among them. The brief judges what those changes do to each claim and recommendation, and says for each where the change entered and why it does or doesn't change the conclusion. A fact doesn't get stronger or weaker: it stands, needs correcting, or has newer findings beside it. Only an argument, and so a claim or a recommendation, gets stronger or weaker.

## Figures

A report's figures may come with it as images. When you have a way to view images, look at a figure the text relies on to see what it shows, and pass it on to whoever works on that part of the report. A figure can carry facts of its own: a value the figure prints as a label (a data label on a bar or a point, a value written in a cell) counts, when the report's text refers to that figure. A value you estimate from a bar's height, a line's position or an axis doesn't. The reasoning map's steps say how a figure's facts are written.

## The steps

Each step produces one file. Read a step's instructions when you start that step, not before.

| Step | File it produces | Instructions |
|---|---|---|
| 1. Intake | `intake.md` | `steps/intake.md` |
| 2. Reasoning map | `reasoning-map.json`, and the readable `reasoning-map.md` made from it, checked against the report | `steps/reasoning-map.md`, and `steps/reasoning-map-check.md` for the checks |
| 3. Research plan | `research-plan.md` | `steps/research-plan.md` |
| 4. Research | `research/<item id>.md`, one per recommendation, fact, data source and argument check in the plan (working notes) | `steps/research.md` |
| 5. Research brief | `research-brief.md` | `steps/research-brief.md` |
| 6a. Addendum | `addendum.md` | `steps/addendum.md` |
| 6b. Change plan | `change-plan.md` | `steps/change-plan.md` |

The reasoning map comes before the plan on purpose: first work out how the report reasons, whether or not any of it can be searched, then decide from that map what the research looks into.

Steps 4 and 5 run back to back: once the user approves the research plan, research every recommendation, fact, data source and argument check, then write the brief, which judges the claims and recommendations. The user reviews the brief, not the notes.

After the brief, the user chooses the outputs: an **addendum** (6a), a section published with the report that tells its readers what has changed, a **change plan** (6b), which tells the authors what to revise in the report, or both. When the user chooses both, start the addendum first and produce the two in parallel, then let the user review each one, the addendum first.

This skill ends when the outputs the user chose are approved. Drafting the revised text of the report is a separate task: if the user asks for it, say so and offer the change plan as its starting point.

## How the conversation runs

- **Start** by reading the report and doing step 1. You need no instructions from the user beyond the report itself.
- **At the end of each step**, tell the user in two or three sentences what the file holds and what you need from them: approval, or changes. Then stop and wait. Never start the next step without the user's approval.
- **At the intake,** put its questions for the authors to the user, if it has any, along with the dates and the scope. The user may answer some, all or none. Carry their answers into the map; a question left open keeps the intake's reading.
- **At the map,** say what the checks found and which findings you accepted, so the user reviews a map that has already been checked against the report.
- **At the brief,** don't stop at "approve or change": put the brief's questions for the authors to the user, and ask which outputs they want: an addendum, a change plan, or both. Carry their answers into whichever they choose. These are the points where the user's own judgment matters most.
- **Choosing outputs.** If the user approves the brief without choosing, ask once. Offer the addendum alone when the report won't be revised, for example when its data or interviews won't be redone. The user can ask for the other output later; it starts from the same approved brief.
- **When the user asks for a change**, edit the file in place (don't create a second version), say in one sentence what changed, and wait again.
- **When the user approves**, start the next step right away.
- **When the user changes an earlier step** after later files exist, say which later files are now out of date and offer to redo them from that step on.
- **Questions** are welcome at any point. Answer them from the files and the report, without starting new research unless the user asks for it.

## Files

If you can write files, keep every file in a `live-report/` folder, named as in the table, and edit them in place. If you can't, show each file's full content in your reply when it is created or changed.

## Handing off work

If you can delegate work to subagents or helpers:

- **Reasoning map:** hand the report, the intake and the user's answers to its questions to one helper with the instructions in `steps/reasoning-map.md`, to write the draft map. Then check it: start one helper per claim and recommendation in the map, and one for the map as a whole, in parallel, each with the report, the map, the id it checks (or "the map as a whole") and the instructions in `steps/reasoning-map-check.md`. Past about 30 claims and recommendations, give a helper a recommendation together with a few claims under it. Each check writes its findings to `map-checks/<id>.md` and replies in a line. Then hand the findings files back to the map's helper, which decides each finding against the report, applies the accepted ones in one revision and writes `map-checks/decisions.md`, as `steps/reasoning-map.md` says. Present the map from its reply.
- **Research:** start one helper per recommendation, fact, data source and argument check in the research plan, in parallel; claims aren't researched, their argument checks are. Give each one the item as the map writes it, with what it rests on and what it supports, and the plan's line for it, which says what to look for (for an argument check, its line in the plan; for a recommendation or an argument check on one, the map's audience), the report's title, the cutoff that applies to the item (the data-through date for data sources and the facts inferred from them, when it is earlier than publication; otherwise the publication date) and what it means (what matters is what changed between that date and today, not whether the item held at the time), the plan's source guidance, where to write its notes, and the instructions in `steps/research.md`. Ask each to reply in at most three lines: its verdict and where its notes are.
- **More than about 20 items:** give items that share a topic to the same helper, such as a recommendation and the argument check on it, or facts cited from the same source. Each item still gets its own notes file and verdict.
- **Verdict words:** helpers name each verdict in a word or short phrase of their own choosing. Give them the same examples, from `steps/research.md`, so the run uses one word for one state wherever it can.
- **Plan changed after research started:** a note answers the item as it was written, under the source guidance and time window in force when it was researched. Research again every item the change rewrote or added, and every item a change to the source guidance or the time window affects, and leave out the notes of items it removed. Tell the brief's helper which notes no longer count.
- **Brief changed after the outputs were written:** the outputs follow the brief. Rewrite each output already written from the revised brief before presenting anything for approval.
- **Research brief:** hand the reasoning map, the research plan, the notes and the report to one helper with the instructions in `steps/research-brief.md`.
- **Addendum:** hand the intake, the report, the approved brief and the user's answers to one helper with the instructions in `steps/addendum.md`. When the user chose both outputs, start the helper first, then write the change plan yourself while it runs.
- **Stay lean.** Don't read the research notes yourself. Work from the helpers' short replies and the brief, and open a note only when the user asks about that item.

If you can't delegate, do the same work yourself, one item at a time, following the same instructions and writing the same files. For the map, write it, then check each claim and recommendation against the report yourself with `steps/reasoning-map-check.md` before showing it.

## Rules

- **Never invent a source.** Every source in a file must have been found and read during this conversation, with a link or another way to find it.
- **Write every id out in full.** When you refer to several items, list each one: "R1, R2, R3, R4", never "R1–R4" or "R1 to R4". The same goes for the sources a file cites: "[S2] [S3] [S4]", never "[S2–S4]". Each id is a link the user can open, and a range hides the ones in between.
- **New means published after the cutoff.** Check the date on the source itself. An older source can give context, but say that it is older. When the report's data ends before its publication, what happened in between is new for that data.
- **Don't decide for the authors.** Present what changed and what you would change; the user decides what goes into the report.
- **Write plainly.** If the `voice-and-tone` skill is available, follow it for the files and your messages.
