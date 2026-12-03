# Step 2: Research plan

Before any searching, agree with the user on what to look for and where. The plan is the research's contract: helpers research exactly the items in it, using the sources it names.

## Map the report

Read the report through the framework in `SKILL.md`: recommendations rest on claims and address an audience, claims rest on facts, and facts rest on data or on a cited source, each linked by an argument or an inference. Map the parts the update depends on, from the top down. The plan is a catalog linked both ways: every item says what it rests on and what it supports, by id.

### Audience

Who the report is for, as the intake describes it, in a few sentences. Where the user answered the intake's questions, use their answers and say so.

### Recommendations

What the report says should be done, and by whom. List every recommendation in scope, close to the report's wording, and for each one the claims it rests on. Recommendations are researched: whether they were adopted, whether they worked, and whether others have since recommended something different.

Give each recommendation an id, `R1`, `R2`….

### Claims

What the report concludes from its facts: its findings and judgments, including forecasts and expectations ("is likely to", "within the next few years"). List the ones the recommendations and the summary depend on, and for each one the facts it rests on. Claims are not researched directly: the brief judges them from their facts and from their argument checks.

Give each claim an id, `C1`, `C2`….

### The argument: "Because"

Every recommendation and claim says, in one sentence, why it follows from what it rests on. This is the argument the brief tests changes against, so make it specific: a definition ("a household counts as cost-burdened when rent takes more than 30 percent of income"), an assumption ("survey answers reflect what people actually do"), a goal ("the agency wants to shorten wait times"), or a line of reasoning. A recommendation's "Because" can name the audience's goal when that is what links its claims to it.

Mark where it comes from:

- **(stated, <where>)**: the report gives the reason, in any form: an explicit "because", a definition in the methods, a footnote, a framing paragraph. Say where.
- **(inferred)**: the report doesn't spell it out, but the reasoning is clear from the text. Write it as you read it.
- **(not explicit)**: you can't tell why the report draws this conclusion. Say what is missing instead of supplying a reason.

Never present an inferred argument as the authors' own words.

### Facts

The findings the claims rest on that could have changed since publication. State each one in your own words, with its scope: what was measured or counted, by what criterion or definition, in what setup, for which population and when. "In the 2024 survey, 38 percent of renters spent more than 30 percent of their income on rent" is a fact; "housing has become unaffordable for most renters" is a claim about it. Test each one: if someone could accept the same data and method and still deny it, it is a claim and belongs in Claims. Don't copy the report's summary sentences: they are usually claims.

Facts include:

- figures and descriptions of the world, especially dated ones ("currently", "as of", "the latest data", "to date");
- descriptions of laws, policies, programs, institutions and who leads them;
- findings of other research the report cites;
- the authors' own findings from their data, such as a survey result or a model's estimate.

For each fact, say where it comes from:

- **Derived:** the authors' own inference, naming the method and the data (`Derived: regression over D1`).
- **Cited:** a source the report cites, named as the report cites it (`Cited: the 2024 national housing survey, the report's reference 12`).

Skip facts that can't change (definitions, history before the report, the authors' own method) and facts no claim depends on. One fact per idea: if three sentences say the same thing, check it once.

Give each fact an id, `F1`, `F2`….

### Data

The data the report's figures come from: a public statistical series, a survey, a dataset, a benchmark. List the ones the facts depend on and that may have newer releases. Research looks for the newer release and for other sources that measure the same thing; it doesn't rerun the authors' analysis.

Give each data source an id, `D1`, `D2`….

## Argument checks

Facts can stand while an argument changes: a new fact can bear on its premise, or others can argue differently from the same facts and reach another conclusion. Plan one argument check for each recommendation, and for each claim the recommendations depend on whose "Because" is a definition, an assumption or a judgment others could dispute. A check names its target and the premise it tests, and looks for:

- new facts since the cutoff that bear on that premise (a new law changes a recommendation's goal; a new study tests an assumption);
- alternative arguments published since, on the same question: a different definition, assumption or goal, and the conclusion it leads to.

A recommendation's check also looks at its audience: whether a change of administration, priorities or responsibilities since the cutoff changes what the audience would want or could do.

Give each check an id, `A1`, `A2`…, and name what it tests: "A1 (on C2's premise that survey answers reflect what people actually do)". Then quote what the report itself already concedes about that premise, with where: its limitations, its qualifiers, a "theoretical" or "not validated". Researchers don't read the report, so this is how they tell an argument the report already answers from a new one. Write "nothing conceded" when the report concedes nothing. Don't plan searches for new topics the report never touched: every check aims at an argument in the report.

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

Aim for about 20 researched items or fewer: recommendations, facts, data and argument checks together. Claims don't count, since they aren't searched. Every recommendation is researched. Past about 20, items that share a topic can go to one researcher (see `SKILL.md`), so prefer grouping to dropping. A report with more candidates still needs choices: keep the facts that the most important claims rest on, and list the rest under "Not included" so the user can swap them in.

## Write `research-plan.md`

```markdown
# Research plan

What will be researched, and where, before any searching starts.

## Time window

Published after <publication date>. <If the data ends earlier: for D… and the facts derived from them, anything after <data-through date> counts as new.>

## Audience

<Who the report is for and what they are after, in a few sentences.>

## Recommendations

What the report says should be done. Researched: adopted, effective, recommended differently since.

- **R1 (<section>).** <The recommendation, close to the report's wording.> Rests on C1, C2. Because: <the goal or reasoning> (stated, <where> | inferred | not explicit).
- …

## Claims

What the report claims. Not searched: the brief judges them from their facts and argument checks.

- **C1 (<section>).** <The claim, close to the report's wording.> Rests on F1, F3. Because: <the argument> (stated, <where> | inferred | not explicit). Supports R1.
- …

## Facts to check

- **F1 (<section>).** <The finding, in your words, with its scope.> Derived: <method> over D1. Supports C1.
- **F2 (<section>).** <The finding, with its scope.> Cited: <the source as the report cites it>. Supports C1, C3.
- …

## Data

- **D1.** <The series or dataset, its publisher, and the edition or year the report used.> Supports F1.
- …

## Argument checks

- **A1 (on <R… or C…>'s premise that <the premise>).** <What would bear on it: new facts, alternative arguments, and for a recommendation, changes to its audience.> The report concedes: "<its own caveat or qualifier>" (<section>) | nothing conceded.
- …

## Where to search

- <kinds of sources, with named official sources where known>

## Not used

- <kinds of sources to avoid>

## Not included

- <candidate facts, data or checks left out, if any>
```

Leave out a section that has nothing in it, such as Data for a report built on literature alone, or Recommendations and Audience for a report that makes no recommendations.

Then tell the user how many items will be researched and what that will take: each item means several minutes of searching and reading and dozens of searches, so the time and cost grow with every item, even when items run in parallel. Ask them to add, drop or change recommendations, claims, facts, data, argument checks or sources before you start searching.

When the user asks for a change, edit the plan in place and keep the ids of the items that stay, so earlier references still make sense. A new item takes the next free id of its kind.
