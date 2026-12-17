# Step 2: Reasoning map

Map the report with this framework, layer by layer:

```
Recommendations = argument(claims, audience)
Claims          = argument(facts)
Facts           = inference(data), or cited from another source
```

Before deciding what to research, work out how the report reasons: its data, the facts it draws from them or cites, the claims it argues from those facts, and the recommendations it makes from those claims. The map is a reconstruction of the authors' logic, not a list of things to search. Map everything the in-scope recommendations and claims rest on, whether or not anything about it could have changed since. The research plan (step 3) is derived from the approved map.

## Map the report

Read the report through the framework in `SKILL.md`: recommendations rest on claims and address an audience, claims rest on facts, and facts rest on data or on a cited source, each linked by an argument or an inference. The map is a catalog linked both ways: every item says what it rests on and what it supports, by id. Work out the recommendations first, then the claims they rest on, then the facts and data under those claims: that decides what belongs in the map. Write it from the bottom up, data first, the way the argument is built.

Two people mapping the same report should arrive at the same items in nearly the same words. The rules below are there for that: take the report's words and its own divisions, and never choose your own.

### How an item is written

- **In the report's words.** Each claim, recommendation and fact is the sentence the report states it in, quoted without quotation marks. Edit it only to make it stand alone, and mark every edit as a quotation would: square brackets for words you add or replace ("[The IRT model] fits the data better"), an ellipsis for words you cut. Always resolve a sentence that opens on "this", "these", "it", "they" or "such" ("[The IRT model] fits…"), and add in brackets scope the sentence leaves out but the report states nearby ("[In the 2024 survey,] 38 percent of renters…"). Brackets hold a few words, about ten at most: when a sentence needs more to stand alone, quote a different sentence that states the same thing, such as the one in the body that gives its scope. An ellipsis cuts words within one sentence; never use it to join sentences into one item. Keep hedges and modal verbs exactly as written ("may", "is likely to", "should consider").
- **Where to quote from.** When the report says the same thing in several places, quote it from the place its layer calls for, so every mapping picks the same sentence: a recommendation from where the report lists its recommendations (the first such list, when it lists them more than once, as below); a claim from the conclusions section (from the summary's key findings only when the conclusions don't state it); a fact from the body section that presents the evidence and states its scope, never from the summary or the conclusions' recap of it.
- **Its anchor, verbatim.** Each claim, recommendation and fact also records its anchor: the report's words it comes from, copied exactly, character for character, with nothing added or left out. That is the sentence quoted, or the consecutive sentences when an item merges sentences that repeat one assertion. The item's text is the anchor with your edits: every word outside square brackets and ellipses must be in the anchor, in the same order. The anchor is how the item is found in the report, so copy it from the report, never from memory or from the summary's restatement.
- **Figures from a table or a figure.** When a fact exists only as numbers in a table or a figure, write one plain sentence that reports them, each number as the report prints it, with the table's or figure's number and title in the location. Its anchor is the table's or figure's title, as printed. Report only numbers the report prints: a table's cells and notes, or a figure's caption, notes and the sentences around it. A figure's values that appear only in its image count too, when you can view the image, the figure prints each value as a label (a data label on a bar or a point, a value written in a cell), and the report's text refers to the figure by its number. Report each value exactly as labelled, as an image fact. A value you'd have to estimate from a bar's height, a line's position or an axis is not one: quote the sentence in the body that reports it instead, or leave the fact out.
- **One location.** The location in parentheses is the heading of the section the sentence comes from, as the report writes it: one section, not a list.
- **The report's actors.** Name whoever should act as the report names them ("evaluators", "state attorneys general"); don't generalize or rename them.
- **Report order.** Within each layer, list items in the order the report first states them, so ids follow the report. Where the map is checked by code, ids may be renumbered into that order after the first draft.

### How big an item is

- One item per assertion, at the size the report states it. A sentence with one assertion is one item, even when it is long.
- Split a sentence only when its parts rest on different support (different facts for a claim, different claims for a recommendation). Merge only sentences that repeat the same assertion.
- One layer per sentence. A sentence is mapped once, as a claim or as a fact, by the test under Facts; never as both. When one sentence states a finding and the conclusion drawn from it, map the finding as a fact (quoted from the body) and the conclusion as a claim.
- A table or a figure is one fact, unless a claim relies on one of its rows or values in particular: then that row or value is its own fact.

### Audience

Who the report is for, as the intake describes it, in a few sentences. Where the user answered the intake's questions, use their answers and say so.

### Recommendations

What the report says should be done, and by whom. Which statements count:

- When the report presents its recommendations as such (a numbered or bulleted list, a "Recommendations", "Priority needs" or similar section, or a list in the summary), map exactly those, one item per entry, and nothing else as a recommendation. When an entry has sub-points, the sub-points are part of the entry, not items of their own.
- When it presents them more than once (in the summary and again in a closing section, or in a list and again in a table), map the first such list in the report and quote every entry from it, even where a later one words an entry more fully. A later presentation adds no items and no anchors: use it only to understand an entry, or to add in brackets scope the first list leaves out. Take an entry from a later list only when the first one leaves it out.
- When it presents a longer list of other needs, options or ideas beside its recommendations (a table of every need a workshop raised, say), that list is not a set of recommendations: map it as one fact, citing the table or section, if a claim rests on it.
- Only when the report presents no recommendations as such, map the calls to action its conclusions make, one per sentence.

For each one, list the claims it rests on. Give each recommendation an id, `R1`, `R2`….

### Claims

What the report concludes from its facts: its judgments, including forecasts and expectations ("is likely to", "within the next few years"). Like the recommendations, the claims are a closed list. Which statements count:

- Every conclusion the report states in its conclusions section (Conclusion, Conclusions, or the closing section that plays that part) and in a key-findings list in its summary, one item per assertion. A conclusion both state is one item, quoted from the conclusions.
- Any claim a recommendation gives as its reason, in its own text or in the sentences that present it, wherever the report states it.
- Nothing else. A judgment made only in the body, which neither the conclusions nor a recommendation relies on, stays out.
- When the report has neither a conclusions section nor key findings, take the conclusions stated at the end of each results section.

A sentence in the conclusions that reports a measurement or a count ("only 10 percent of the items were needed…") is a fact, not a claim: map it under Facts, quoted from the body where the report presents it.

For each claim, list the facts it rests on.

Give each claim an id, `C1`, `C2`….

### Facts

The evidence the report gives for a mapped claim: what it points to when it argues that claim. A fact is something measured, counted, observed or cited: "In the 2024 survey, 38 percent of renters spent more than 30 percent of their income on rent" is a fact; "housing has become unaffordable for most renters" is a claim about it. Test each one: if someone could accept the same data and method and still deny it, it is a claim and belongs in Claims. Each fact carries its scope (what was measured, by what criterion, in what setup, for which population and when), in the sentence or added in brackets from where the report states it.

Facts include:

- figures and descriptions of the world, especially dated ones ("currently", "as of", "the latest data", "to date");
- descriptions of laws, policies, programs, institutions and who leads them;
- findings of other research the report cites;
- the authors' own findings from their data, such as a survey result or a model's estimate.

Map only facts a mapped claim rests on, including ones that can't change since publication: they are part of the argument even when nothing about them will be researched. Leave out background no claim uses, such as material that only motivates the study.

For each fact, say where it comes from:

- **Derived:** the authors' own inference, naming the method and the data (`Derived: regression over D1`).
- **Cited:** a source the report cites, named as the report cites it (`Cited: the 2024 national housing survey, the report's reference 12`).

Give each fact an id, `F1`, `F2`….

### Data

The data the derived facts come from: a public statistical series, a survey, a dataset, a benchmark. List the ones a mapped fact depends on, by the name the report uses, with the publisher and the edition or year the report used.

Give each data source an id, `D1`, `D2`….

### The argument: "Because"

Every recommendation and claim says, in one sentence, why it follows from what it rests on. This is the argument the brief tests changes against, so make it specific: a definition ("a household counts as cost-burdened when rent takes more than 30 percent of income"), an assumption ("survey answers reflect what people actually do"), a goal ("the agency wants to shorten wait times"), or a line of reasoning. A recommendation's "Because" can name the audience's goal when that is what links its claims to it. When the report states the reason, use its words here too.

Mark where it comes from:

- **(stated, <where>)**: the report gives the reason, in any form: an explicit "because", a definition in the methods, a footnote, a framing paragraph. Say where.
- **(inferred)**: the report doesn't spell it out, but the reasoning is clear from the text. Write it as you read it.
- **(not explicit)**: you can't tell why the report draws this conclusion. Say what is missing instead of supplying a reason.

Never present an inferred argument as the authors' own words.

## Write the map

Write the map as JSON to `reasoning-map.json`, so it can be read and checked as data. The readable `reasoning-map.md` is made from it:

- **When you have a way to check the map** (a tool that checks `reasoning-map.json`), write only the JSON, check it after every write or edit, and fix what the check reports until it says the map is sound. The check renders `reasoning-map.md` for you; never edit that file by hand.
- **Otherwise,** write both files: the JSON, then `reasoning-map.md` from it in the format below. Check the JSON yourself against the rules under "The JSON" first.

### The JSON

```json
{
  "report": "<the report's path, as you were given it>",
  "audience": "<who the report is for and what they are after, in a few sentences>",
  "data": [
    {"id": "D1", "text": "<the series or dataset as the report names it, its publisher, and the edition or year the report used>"}
  ],
  "facts": [
    {"id": "F1", "section": "<section heading>", "text": "<the report's sentence, edits in brackets>", "anchor": "<the report's sentence, verbatim>", "derived": {"method": "<method>", "data": ["D1"]}},
    {"id": "F2", "section": "<Table 3, its title>", "text": "<one sentence reporting the table's figures>", "anchor": "<Table 3's title, verbatim>", "kind": "table", "label": "Table 3", "cited": "<the source as the report cites it>"}
  ],
  "claims": [
    {"id": "C1", "section": "<section heading>", "text": "<the report's sentence, edits in brackets>", "anchor": "<the report's sentence, verbatim>", "rests_on": ["F1", "F2"], "because": {"reason": "<the argument>", "basis": "stated", "where": "<where the report states it>"}}
  ],
  "recommendations": [
    {"id": "R1", "section": "<section heading>", "text": "<the report's sentence, edits in brackets>", "anchor": "<the report's sentence, verbatim>", "rests_on": ["C1"], "because": {"reason": "<the goal or reasoning>", "basis": "inferred"}}
  ]
}
```

- `basis` is `stated` (with `where`), `inferred` or `not explicit`, as under "The argument".
- A fact is either `derived` (a method and the data it runs over) or `cited` (the source), never both.
- A fact that reports a table's or a figure's figures has `"kind": "table"` or `"kind": "figure"`, and, when the report numbers it, a `label`: the table or figure as the report numbers it ("Table 3", "Figure 2"). Its text is your sentence and its anchor the title, starting with the label, so the text needn't quote the anchor, but every number in it is one the report prints with that table or figure. A number the report prints elsewhere, such as the survey's size in its methods, goes in [brackets], as scope. A fact whose values are read from a figure's image labels is `"kind": "image"`, with the figure's `label` (an image fact needs a figure the report numbers) and its title as the anchor: code can't read the image, so its map check looks at the figure instead. Every other fact is `"kind": "quote"`, the default, which you can leave out: its text quotes its anchor, as a claim's and a recommendation's text does.
- Links run one way, down: a recommendation rests on claims, a claim on facts, a derived fact on data. What an item supports is worked out from them, so don't write it. A conclusion the report states without evidence rests on nothing (`"rests_on": []`), and its "because" says so (`not explicit`).
- Every fact and data source is something an item rests on; leave out any that nothing does.
- A data source may carry an `anchor` too, when the report names it in a sentence worth pointing to.
- Use an empty list for a layer with nothing in it. `notes`, a string, holds anything the reader needs before the items, such as scope or reading notes.

### `reasoning-map.md`

```markdown
# Reasoning map

How the report reasons, from its data up to its recommendations.

## Audience

<Who the report is for and what they are after, in a few sentences.>

## Data

- **D1.** <The series or dataset as the report names it, its publisher, and the edition or year the report used.> Supports F1.
- …

## Facts

- **F1 (<section heading>).** <The report's sentence, edits in brackets.> Derived: <method> over D1. Supports C1.
- **F2 (<Table 3, its title>).** <One sentence reporting the table's figures.> (Summary of Table 3.) Cited: <the source as the report cites it>. Supports C1, C3.
- …

## Claims

- **C1 (<section heading>).** <The report's sentence, edits in brackets.> Rests on F1, F2. Because: <the argument> (stated, <where> | inferred | not explicit). Supports R1.
- …

## Recommendations

- **R1 (<section heading>).** <The report's sentence, edits in brackets.> Rests on C1, C2. Because: <the goal or reasoning> (stated, <where> | inferred | not explicit).
- …
```

Leave out a section that has nothing in it, such as Data for a report built on literature alone, or Recommendations and Audience for a report that makes no recommendations. The location is the section alone. A fact that reports a table or a figure is marked as the map's summary of it, as F2 is above; an image fact, as read from the figure's labels.

Write ids as plain text, as the template does (`**F1 (Methods).**`, `Rests on F1, F2`): no HTML anchors and no Markdown links around them. Wherever the map is shown, the ids are linked for the reader.

## Check the map

Before showing the map to the user, have it checked against the report, as `SKILL.md` describes: one check per claim and recommendation, following `steps/reasoning-map-check.md`, and one check of the map as a whole. Each check writes its findings to `map-checks/<id>.md` (`map-checks/map.md` for the map as a whole); none of them edits the map.

Then decide the findings and revise the map, in one pass: the helper that drafted the map does this when you can hand it off, so a long list of findings never runs through the conversation. Read every findings file, and for each finding find the passage it quotes in the report (search for many passages at once, not one at a time):

- **Accept** it when the passage is in the report and says what the finding claims, and the change fits the instructions above: a missing fact a claim rests on, a wrong link, a claim filed as a fact, a "Because" marked stated that the report never states, an item that departs from the report's sentence, or one split or counted against the rules.
- **Reject** it when the passage isn't in the report or doesn't say that, when the item is out of scope, or when it adds a fact no claim depends on.

When two findings conflict, decide from the report, not from which check is more confident.

Apply every accepted finding in one rewrite of `reasoning-map.json`, not one edit at a time. Then check it again when you can; otherwise write `reasoning-map.md` again from the revised JSON, so the readable map is the revised one. A new item takes the next free id of its kind, every link that should point to it is updated both ways, and the ids of the items that stay don't change. Then write `map-checks/decisions.md`: every finding, by the item it is about, with "accepted" or "rejected" and a few words on why, so the user can see what the checks raised and contest a rejection.

## Present the map

Tell the user in a few sentences what the map holds (how many data sources, facts, claims and recommendations), how many findings the checks raised, and how many were accepted and rejected, naming the most important of each. Ask them to correct anything the map gets wrong about how the report reasons: a missing fact or claim, a wrong link, an argument the authors don't make. The research plan follows once they approve it.

When the user asks for a change, edit `reasoning-map.json` in place and keep the ids of the items that stay, so earlier references still make sense; a new item takes the next free id of its kind. Then check it, or write `reasoning-map.md` again from it, so the two files never disagree. When a helper drafted the map, hand the change to that helper.
