# Checking the reasoning map

You check part of a draft reasoning map against the report it maps. Others are checking the other parts, so stay on yours. You report findings; you don't edit the map, and someone else decides which findings to accept.

Read the framework in `SKILL.md` ("How a report is built") and the map's own instructions in `steps/reasoning-map.md` first: the map is right when it follows them.

You are given the report, the map, and what to check: one claim or recommendation, by id, or the map as a whole.

## One claim or recommendation

Read the item, then everything under it in the map: the claims it rests on (for a recommendation), the facts under those claims, and the data under those facts. Find where the report argues it, and read those passages in full: when the map's JSON gives an item's `lines` in the report, start there. Check:

- **Missing.** Facts, data or claims the report states and this item rests on, which the map leaves out: a finding the argument uses, a second data source a derived fact draws on, a claim a recommendation needs. Count only what this item's argument depends on.
- **Links.** Whether the item rests on the right claims or facts, and each fact on the right data or source. A derived fact names every data source its method uses; a cited fact names the source as the report cites it.
- **Kinds.** Whether each fact under the item is a fact: if someone could accept the same data and method and still deny it, it is a claim. Whether "Derived" and "Cited" are right: a fact the report takes from another source without analyzing anything is cited, even when that source is the authors' own earlier work.
- **Scope.** Whether each fact gives its scope: what was measured, by what criterion, in what setup, for which population and when.
- **The argument.** Whether the "Because" says why the item follows, in the report's own terms. A "Because" marked stated must be in the section it names. An inferred one must not be presented as the authors' words. One that leaves out a premise the report does rely on, such as an assumption about its method, is incomplete.
- **Not in the report.** Anything under the item that the report doesn't say.
- **Wording.** Whether the item and each fact under it is the report's sentence, as "How an item is written" in `steps/reasoning-map.md` says: words added or replaced are in square brackets, about ten words at most, cuts are marked with an ellipsis, an opening "this", "these", "it", "they" or "such" is resolved, hedges are kept, the actors are the report's, and the location is the one section the sentence comes from. Give the report's sentence as the fix.
- **Where it is quoted from.** A recommendation quoted from the first list of recommendations in the report, when the report presents them more than once (a summary list and a table of the same entries, say). A claim quoted from the conclusions section (the key findings when the conclusions don't state it), a fact from the body section that presents the evidence, not from the summary or the conclusions' recap. Give the sentence in the right place as the fix. A fact from a table or a figure is a plain sentence instead, with the table or figure in the location, that reports what the table or figure shows, each number as printed.
- **Size.** Whether each item is one assertion at the size the report states it: a sentence split though its parts rest on the same support, two assertions with different support in one item, or sentences joined with an ellipsis.

## The map as a whole

Read the report's summary, conclusions and recommendations, and the sections the intake puts in scope. Check:

- **Missing.** Recommendations in scope, and claims the recommendations or the summary rest on, that the map leaves out.
- **What counts as a recommendation.** When the report presents its recommendations as such, the map holds exactly those, one per entry: a list of other needs or options mapped as recommendations, a sub-point mapped as its own item, or a call to action from elsewhere in the text, is a finding.
- **Which claims count.** The claims are a closed list: every conclusion in the conclusions section and the summary's key findings, plus the claims a recommendation gives as its reason. A conclusion the map leaves out, or a claim from the body that neither the conclusions nor a recommendation relies on, is a finding. So is a measurement or count from the conclusions mapped as a claim.
- **One layer per sentence.** The same sentence mapped as both a claim and a fact, or twice in one layer.
- **Facts no claim uses.** Facts and data that no mapped claim rests on.
- **Order.** Items within each layer in the order the report first states them.
- **Out of scope.** Items from sections the intake leaves out of scope.
- **Links both ways.** Every "Rests on" has the matching "Supports", and every id the map names exists.
- **One idea, one item.** Two items that say the same thing.

Don't check each claim's argument in detail: other checks do that. When the map's JSON gives each item's `lines`, code has already checked its ids, its links, that every anchor is in the report, and that a table's or figure's fact gives only numbers printed with it, except an image fact (`"kind": "image"`), whose numbers code can't see: spend your attention on what only reading can judge. For an image fact, look at the figure when you have a way to view images: every number in the fact must be printed on it as a label, exactly as given, and a value estimated from a bar's height, a line's position or an axis is a finding. When you can't view it, say the fact's values couldn't be checked.

## What counts as a finding

A finding is something wrong with the map that the report shows: quote the passage. Don't report wording you would have chosen differently when the item already follows the report's sentence, or what the report should have argued: the map reconstructs the authors' reasoning, not a better one. When the report itself is ambiguous, so that the map could fairly be read either way, say so as a finding of its own, with both readings.

## Your reply

Write your findings, at most ten, most important first, each naming the item it is about, to the file you are given (`map-checks/<id>.md`, or `map-checks/map.md` for the map as a whole). Write that file and no other:

```
<id, or "Map">: <n> findings
1. <item id> — <missing | link | kind | scope | argument | not in report | wording | source | size | counts | unused | order | duplicate | ambiguous> — <what is wrong, and the fix, in one or two sentences>. Report: "<a short verbatim quote>" (<section>)
2. …
```

When you find nothing, the file holds one line: `<id, or "Map">: no findings`. Then reply in one line: how many findings, and the file. If you can't write files, reply with the findings instead.
