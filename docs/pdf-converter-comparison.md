# Choosing a PDF converter

Measured in December 2026, when markitdown 0.1.5 converted main-document PDFs. The app now uses the setup recommended here, so "today" below means before that change.

## Recommendation

**Use OpenDataLoader 2.7.0 for every PDF except supporting files, in the two-mode setup described below.** It converted 226 pages in 8 seconds using under 1 GB. markitdown takes 17 seconds and 1.4 GB for the same file.

- **It fixes the biggest problem we have today.** Our workflows only accept a quote that sits on a single markdown line. markitdown breaks the text at every printed line, so only 4% of sampled sentences can be quoted whole. With OpenDataLoader it's 92%.
- **It finds 92% of headings.** markitdown finds none.
- **Its weak point is tables.** It gets them right only when the PDF carries usable accessibility tags, as some Word exports do. In the other reports I tested, table rows run together into a paragraph. The words are there, but not the rows and columns.
- **It loses no body text** in the six test reports, but it made one flowchart unreadable (see below).

**Docling gives the best output, but it's too slow.** It took 173 seconds and 3.7 GB on the same report. Faster settings didn't rescue it: 149 seconds with its fast table model, and 104 seconds with tables switched off.

## What the workflows need

I read the workflow code and the skills before scoring, and set the weights from them.

| Need | Weight | Why |
|---|---|---|
| Whole sentences on one line | 30 | `edit_anchoring.py` looks for each quoted passage on a single line and rejects it otherwise |
| Headings found, at the right level | 20 | `sections.py` splits documents at H1 to H4; the skimmability, contents and "About This" checks read headings |
| Tables as rows and columns | 15 | The figures and tables check and the reasoning map compare numbers with the text |
| Reference entries separate and whole | 10 | Reference extraction stores each entry's text and lines |
| Exact characters (measured on dashes) | 10 | Editorial checks quote the text and judge its punctuation |
| No running headers in the text | 5 | They interrupt sentences and look like repeated content |
| Footnote markers set apart from words | 5 | Otherwise "harm.3" reads as a typo or a number |
| Captions and pictures | 5 | The figures check needs both |

Reading order and lost text were checked separately, because failing either would rule a converter out.

## Scores, time and memory

Six RAND reports, 557 pages, the same pages for every converter. Points measure quality only, out of 100, using the weights above. Time is for the 226-page report. Peak memory is the highest on any of the six.

| Converter | Time, 226 pages | Peak memory | Points | Sentences on one line (959) | Headings (359) | Table rows (56) | References whole (698) | Dashes kept (1,206) | Running headers left in |
|---|---|---|---|---|---|---|---|---|---|
| **OpenDataLoader 2.7.0, two modes** | **8 s** | **0.9 GB** | **79** | 92% | 92% | 34% | 82% | 99% | 10 |
| OpenDataLoader, tags only (loses text) | 2 s | 0.6 GB | 79 | 92% | 90% | 34% | 83% | 99% | 9 |
| OpenDataLoader, default mode only | 4 s | 0.8 GB | 73 | 92% | 84% | 0% | 82% | 99% | 23 |
| pdf-inspector 1.27.2 (loses text) | 0.6 s | 0.1 GB | 77 | 82% | 83% | 57% | 56% | 99% | 71 |
| LiteParse 2.26.0 | 1.4 s | 0.2 GB | 71 | 91% | 88% | 66% | 1% | 99% | 124 |
| PyMuPDF 2.3 (AGPL) | 24 s | 0.8 GB | 88 | 82% | 88% | 95% | 81% | 100% | 2 |
| docling 2.159.1, with our repairs | 173 s | 3.7 GB | 95 | 93% | 94% | 95% | 86% | 100% | 2 |
| docling, default text backend, no repairs | 249 s | 3.3 GB | 78 | 92% | 90% | 95% | 85% | 0% | 1 |
| MinerU 4.4.6 | 722 s | 2.9 GB | 82 | 92% | 77% | 84% | 92% | 48% | 4 |
| markitdown 0.1.10 | 9 s | 0.1 GB | 25 | 4% | 0% | 45% | 6% | 100% | 324 |
| pypdfium2 (supporting PDFs today) | 0.3 s | 0.05 GB | 19 | 8% | 0% | 0% | 6% | 100% | 324 |
| **markitdown 0.1.5 (main PDFs today)** | **17 s** | **1.4 GB** | **18** | 4% | 0% | 0% | 6% | 100% | 324 |

Why the fast setup wins once time counts:

- **docling and MinerU** take minutes.
- **PyMuPDF** has the best quality under 30 seconds, but needs a paid licence for closed-source use. If tables matter enough, it's the one to price.
- **pdf-inspector** lost 133 lines of the New York report.
- **LiteParse** runs reference entries together: only 13% stay separate, against 89% for OpenDataLoader.

How to read the table:

- **Timing:** measured on an M4 Mac. Stock docling and MinerU ran beside another conversion, so their times are somewhat high.
- **The weights are my judgement.** Other weights would change the points.
- **Heading levels** count for 5 of the 20 heading points. I checked that sections sit below their chapters on four reports, and left out the New York report, where the check doesn't work for every converter.
- **The app's own quote matcher** is stricter about footnote marks. On the same sentences it accepts 85% from OpenDataLoader, 86% from docling and 4% from markitdown.

**Unseen documents.** I also ran the two-mode setup on two RAND reports I hadn't used (88 pages). It took 3 to 4 seconds each and picked a sound mode for both. I didn't score headings or tables there.

## The two-mode setup

OpenDataLoader can work from the page layout (its default) or from the PDF's accessibility tags. The tags give real tables and better headings, but they can't be trusted alone:

- On RRA4636-1, the tag mode silently dropped 71 lines of body text.
- On one unseen report it found 1 heading, where the default mode found 88.

So the converter runs both and compares each with the PDF's own text. It keeps the tag version only if that loses no more text than the default and has at least 80% as many headings. The times above include all of this. The code is in `lib/services/converters/opendataloader.py`.

## The excerpts that decided it

**A table** (New York leadership report, Table B.2). pypdfium2 today:

```
Outcome Percent Positive Standard Error
School climate
Collaborative teachers −0.638 2.180
Effective leadership −1.539 2.663
```

OpenDataLoader joins all the rows into one paragraph:

```
Collaborative teachers −0.638 2.180 Effective leadership −1.539 2.663 Rigorous instruction …
```

So does the two-mode setup, because this PDF has no usable tags. docling gets it right:

```
| Outcome | Percent Positive | Standard Error |
| - | - | - |
| School climate |  |  |
| Collaborative teachers | −0.638 | 2.180 |
| Effective leadership | −1.539 | 2.663 |
```

**A paragraph in two columns** (RR-2938). markitdown 0.1.5 gets the order right but breaks each line, and splits words:

```
credentials. However, data indicate that fewer than
one in three students who enters a community col-
lege will ever earn a degree or certificate (National
```

markitdown 0.1.10 mixes the two columns:

```
to rethink their approaches to serving the academic nicate the requirements and recommendations for
needs of students. A 2010 study found that among institutions on how to enact these reforms. Reforms
```

OpenDataLoader puts each paragraph on one line, in the right order. So does docling.

**Chapter titles** (working paper WRA1037-1, the closest to a draft). Stock docling took "Chapter 1. Introduction", "Chapter 3. Findings" and "References" for running headers and dropped them. MinerU dropped the chapter titles too. OpenDataLoader finds all 17 headings, and so does docling with our repairs.

## What OpenDataLoader gets wrong

- **It shredded one flowchart** (RRA4036-1, page 62): it took the background grid for a table and cut the words into pieces. The lost-text check missed this. Flowcharts drawn as shapes otherwise come out as scattered words.
- **Most tables turn into running text.** In six more RAND reports (576 pages, 2019 to 2025), about 23 of 115 tables came out as tables, against about 44 with LiteParse. In some of the rest, labels end up away from their numbers, so an agent could misread them. This is the main thing left to improve.
- **Page breaks cut sentences.** On those six reports, 92% of sentences were whole on one line, and most of the rest crossed a page.
- **Footnote markers aren't set apart.** A sentence can end "harm.3", as it does today. Footnotes often come out as list items.
- **Some references are cut or joined:** 89% stay separate from their neighbours.
- **A few running headers stay in,** 10 against 324 today.
- **No bold.** The skimmability check can't see bold lead sentences, as today.
- **Equations are only raw text,** as today.

## More on cost

| | Working paper, 33 pages | RRA4036-1, 80 pages | Race to the Top, 226 pages | Installed size |
|---|---|---|---|---|
| OpenDataLoader, two modes | 1.5 s | 4 s | 8 s | 25 MB + 196 MB of Java |
| markitdown 0.1.5 | 2 s | 6 s | 17 s | in the app today |
| PyMuPDF | 4 s | 8 s | 24 s | 228 MB |
| docling, with our repairs | 17 to 27 s | 41 to 47 s | 173 to 184 s | 1.1 GB + 367 MB of models |
| MinerU | 52 s | 146 s | 722 s | 1.2 GB + about 0.8 GB of models |

- **Same output twice:** yes, byte for byte, on all six reports.
- **Works offline:** yes. With the network blocked it gave the same bytes. It has no models to download.
- **Fits the server:** it needs less memory than markitdown does today, and gives it back when the process ends.

## Licences

| Converter | Code | Models | Problem for us? |
|---|---|---|---|
| docling | MIT | Layout: Apache-2.0. Tables: CDLA-Permissive-2.0 and Apache-2.0 | No. Its dependencies are permissive, apart from two MPL-2.0 packages (certifi, tqdm), which are fine to use unmodified |
| OpenDataLoader | Apache-2.0 | None in the mode I ran | No |
| LiteParse, pdf-inspector | Apache-2.0, MIT | None | No |
| MinerU | Its own licence, based on Apache-2.0 | Not checked separately | **Yes.** Online services must state prominently that they use MinerU, and very large companies need a commercial licence. Telemetry is on until you disable it |
| PyMuPDF | **AGPL-3.0** or paid | Not checked | **Yes.** AGPL doesn't suit this MIT repo without the paid licence |
| marker | Apache-2.0 | Modified OpenRAIL-M | **Yes, so I didn't run it.** Organisations above $5M in revenue or funding can't use the models commercially |

This is my reading, not legal advice.

**Also left out:** olmOCR and similar vision models (need a GPU), nougat and extractous (no longer maintained), and markdrop (GPL). I skipped unstructured, kreuzberg, pdf-oxide and PaddleOCR to keep the list short, so I can't say how they'd do.

## What adopting it changed

- **Existing projects:** nothing, unless they're reconverted. Markdown is stored once and reused. Reconverting moves every line, so saved issues and edits would point to the wrong place. Use the new converter for new uploads only.
- **Java:** OpenDataLoader needs Java 11 or later, and fails without it. The simplest way to get it is the `jdk4py` package, which carries Java 25 inside a Python wheel, so `uv sync` installs everything for Docker, CI and local work. With it, all six reports came out byte for byte the same on my Mac. The two packages add about 134 MB on Linux. A cut-down Java built with `jlink` in the Dockerfile would add about 75 MB (measured on a Mac), but leaves local setup and CI to install Java themselves. Debian's Java package adds about 227 MB in total.
- **Java's licence:** GPL-2.0 with the Classpath Exception, as for any OpenJDK build. It runs as a separate program, so it doesn't affect our code's licence.
- **How it runs:** as a short Java process per reading, two per PDF, one PDF at a time across the API's workers. Java's memory is capped: the 226-page report peaked at 567 MB on Linux, with the same text as before. If it fails, the PDF's plain text from pypdfium2 is used instead.
- **Images:** main PDFs get their pictures for the first time, through the existing image extraction. OpenDataLoader exports cropped pictures whole, so we render those from the page instead, showing only what a reader sees. Bullets, shadows and blank boxes are filtered out (one report had 218 pictures, 4 worth keeping), but logos stay. Charts drawn as vector graphics aren't pictures, so they still don't come through.
- **Reviewer and response memos, and Review Assistant files:** switched too. On three sample memos printed to PDF, OpenDataLoader kept each paragraph whole, and in the response memo it marked the reviewer's points as headings. Neither converter keeps bold.
- **Chat attachments:** switched too. A short PDF takes about half a second, but waits its turn if a long report is being converted.
- **Supporting PDFs:** the exception, uploaded or downloaded. They stay on pypdfium2, because a project can have hundreds and it's fast and light. It lost no text.

markitdown no longer reads PDFs at all: its PDF add-on is gone from our dependencies.

## What I couldn't test

- **Speed on a production server.** In a Linux container with 2 CPUs and 2 GB on my Mac, the 226-page report took 8 seconds.
- **The app's full Docker image.** The converter ran in the same base image (ARM), but I didn't build ours.
- **Better tables for untagged PDFs.** Taking only the tables from a second fast tool, or giving agents a picture of each table, might close the gap. I haven't tried either.
- **A real unpublished draft.** All the PDFs are published. Two are Word exports and one uses RAND's Word template.
- **Scanned PDFs.** I kept text recognition off, so a scan would still come out almost empty.
- **The workflows end to end.** I measured the markdown, not the issues the agents then report.

## Test set

| Report | Pages | Why |
|---|---|---|
| RRA4036-1 (in the repo) | 80 | Footnotes, boxes, equations |
| RRA4636-1 (in the repo) | 102 | Word export, footnotes, figures |
| WRA1037-1 (ERIC ED636070) | 33 | Working paper in RAND's Word template |
| RR-2938 (ERIC ED608248) | 24 | Two columns, a rotated table |
| New York leadership evaluation (ERIC ED604595) | 92 | Statistical tables |
| Race to the Top evaluation, AIR and RAND (ERIC ED579877) | 226 | Word export, 127 tables and figures |

rand.org refused automated downloads, so I took the public copies from ERIC. No document was sent to any service.

I set the expected headings from each report's contents page or bookmarks, and copied the table rows by hand from the rendered pages.

Sources: [docling](https://github.com/docling-project/docling), [docling models](https://huggingface.co/docling-project), [MinerU](https://github.com/opendatalab/MinerU), [OpenDataLoader](https://github.com/opendataloader-project/opendataloader-pdf), [marker](https://github.com/datalab-to/marker), [PyMuPDF](https://github.com/pymupdf/PyMuPDF), [ERIC](https://eric.ed.gov).
