# Step 1: Intake

Establish what the report is, when it was published, when its data ends, who it is for, and what the update covers. Everything later depends on these dates: they are the cutoffs after which material counts as new.

## What to find

- **Title and authors.**
- **Publisher** and, if given, the report's series or number.
- **Publication date.** Look at the cover, the front matter, the copyright line and the citation suggested in the report. If you find only a year, say so. If you find nothing, ask the user; don't guess.
- **Data through.** The date the report's data ends: its newest observation, survey wave, model, release or event, from its tables, appendixes and "as of" statements. Reports often go to press months after their data closes. If it ends noticeably before publication, record it: what happened in between is new too, even though it predates the report. If you can't tell, say so.
- **Sections.** The report's main sections, by their headings.
- **What the conclusions rest on.** Most reports argue from facts drawn from literature, policy, interviews and events, which web research can update. Some draw facts from data through their own analysis. Name the data sources the report uses (a public statistical series, a survey, a dataset, a simulation): the research can look for newer releases of public data, but updating the authors' own estimates means rerunning their analysis, which this process does not do.

## Audience

Who the report is for: who would act on its recommendations, and what they are after. A few sentences are enough. Say whether the report states it (a "who this report is for" section, a sponsor in the front matter) or you read it from the text, and say so plainly when you can't tell. Never present your reading as the authors' words. Leave the section out for a report that makes no recommendations.

## Questions for the authors

When the audience isn't clear from the report and the recommendations depend on it, ask one or two questions about it. Say what you read, so the user can confirm or correct it in a few words. When the report states its audience, leave the section out.

## Scope

By default, every section of the body is in scope. Front matter, references and appendices are out of scope unless the user says otherwise. The user may also narrow the scope to some sections or topics.

For the default scope, write “All body sections” under “In scope” and “Front matter, references and appendices” under “Out of scope”. List section headings separately in Notes. For a custom scope, list the included and excluded sections or topics explicitly.

## Write `intake.md`

```markdown
# Intake

- **Title:** …
- **Authors:** …
- **Publisher:** …
- **Published:** <date, as precise as the report allows>
- **Data through:** <date, or "same as publication", or "unclear">
- **Cutoff for new material:** published after <publication date>; for the report's data and the facts inferred from it, after <data-through date>, if earlier

## In scope

- <section heading>
- …

## Out of scope

- <front matter, references, appendices, or what the user excluded>

## Audience

<Who would act on the recommendations and what they are after, in a few sentences; whether the report states it (where) or you read it from the text.>

## Notes

- <what the conclusions rest on: the kinds of facts, the data sources named, and anything this process can't update>

## Questions for the authors

1. **Audience.** <A question about the audience, with what you read in the report.>
```

Then tell the user the dates you found, the scope and the audience, and ask them to confirm or correct them and to answer the questions they can.
