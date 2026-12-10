# Step 3: Research plan

Before any searching, agree with the user on what to look for and where. The plan is the research's contract: helpers research exactly the items in it, using the sources it names. It is derived from the approved reasoning map (`reasoning-map.md`): every item it researches is an item of the map, or an argument check on one, under the map's id. The map already says what each item is and how it fits the argument, so the plan doesn't repeat it: it says what the research will look for.

## Choose what to research

The map holds the whole argument; the plan picks the parts that can have changed in the world and that the research can look into.

- **Recommendations.** Every recommendation is researched: whether it was adopted, whether it worked, and whether others have since recommended something different.
- **Facts.** The facts that could have changed since publication and that the important claims rest on. Leave out facts that can't change, such as definitions or history before the report.
- **Data.** The data sources the chosen facts depend on that may have newer releases. Research looks for the newer release and for other sources that measure the same thing; it doesn't rerun the authors' analysis.
- **Claims** are not researched directly: the brief judges them from their facts and from their argument checks.

For each chosen item, name it by its map id and say in a sentence or two what the research looks for: the specific release, correction, adoption, study or event that would change it, named as precisely as you can ("a 2025 edition of the survey", "whether the agency issued the guidance R2 calls for"). Add where to look when the item has its own best sources (the dataset's publisher, the agency that would act); otherwise the plan's general source guidance applies. Don't restate the item, its links or its argument: researchers get those from the map.

## Argument checks

Facts can stand while an argument changes: a new fact can bear on its premise, or others can argue differently from the same facts and reach another conclusion. Plan one argument check for each recommendation, and for each claim the recommendations depend on whose "Because" in the map is a definition, an assumption or a judgment others could dispute. A check names its target and the premise it tests, and looks for:

- new facts since the cutoff that bear on that premise (a new law changes a recommendation's goal; a new study tests an assumption);
- alternative arguments published since, on the same question: a different definition, assumption or goal, and the conclusion it leads to.

A recommendation's check also looks at its audience: whether a change of administration, priorities or responsibilities since the cutoff changes what the audience would want or could do.

Give each check an id, `A1`, `A2`…, and name what it tests: "A1 (on C2's premise that survey answers reflect what people actually do)". Then quote what the report itself already concedes about that premise, with where: its limitations, its qualifiers, a "theoretical" or "not validated". Researchers don't read the report, so this is how they tell an argument the report already answers from a new one. Write "nothing conceded" when the report concedes nothing. Don't plan searches for new topics the report never touched: every check aims at an argument in the map.

## Where to search

Say which kinds of sources the research should use, fitted to the report's field. For policy research that usually means, roughly in order of weight:

- legislation, regulations and official journals;
- government agencies, their data releases and statistics;
- intergovernmental organizations;
- peer-reviewed research, and reports by established research organizations;
- major news outlets, for events and their dates;
- company announcements, only for that company's own products and decisions.

Name the main official sources for the report's countries and topics where you can (a national statistics office, a legislature's site, a regulator). Exclude what the research should not rely on: unsourced blogs, content farms, AI-generated summaries, press releases presented as evidence for claims beyond the issuer's own actions. Add any files the user provides; they count as sources like any other.

## Size

Aim for about 20 researched items or fewer: recommendations, facts, data and argument checks together. Every recommendation is researched. Past about 20, items that share a topic can go to one researcher (see `SKILL.md`), so prefer grouping to dropping. A map with more candidates still needs choices: keep the facts that the most important claims rest on, and list the rest under "Not included" so the user can swap them in.

## Write `research-plan.md`

```markdown
# Research plan

What will be researched, and where, before any searching starts. Each item is the reasoning map's, under its id.

## Time window

Published after <publication date>. <If the data ends earlier: for D… and the facts derived from them, anything after <data-through date> counts as new.>

## Recommendations

Researched: adopted, effective, recommended differently since.

- **R1.** Look for: <what would show it adopted, working or argued against, named precisely>. Where: <the item's own best sources, if any>.
- …

## Facts to check

- **F1.** Look for: <the correction, newer finding or newer edition that would change it>. Where: <…>.
- …

## Data

- **D1.** Look for: <the newer release, and what else now measures the same thing>. Where: <the publisher, …>.
- …

## Argument checks

- **A1 (on <R… or C…>'s premise that <the premise>).** Look for: <the new facts or alternative arguments that would bear on it, and for a recommendation, changes to its audience>. The report concedes: "<its own caveat or qualifier>" (<section>) | nothing conceded.
- …

## Where to search

- <kinds of sources, with named official sources where known>

## Not used

- <kinds of sources to avoid>

## Not included

- <items of the map left out of the research, by id, with a few words on why: F4 (a definition, can't change)>
```

Leave out a section that has nothing in it, such as Data for a report built on literature alone, or Recommendations for a report that makes no recommendations. Write ids as plain text, as in the template: no HTML anchors and no Markdown links around them.

Then tell the user how many items will be researched and what that will take: each item means several minutes of searching and reading and dozens of searches, so the time and cost grow with every item, even when items run in parallel. Ask them to add, drop or change facts, data, argument checks or sources before you start searching. A change to the report's reasoning itself (a missing claim, a wrong link) belongs in the map: edit the map first, then the plan.

When the user asks for a change, edit the plan in place and keep the ids of the items that stay, so earlier references still make sense. A new argument check takes the next free id; a fact or data source added to the research keeps its id from the map.
