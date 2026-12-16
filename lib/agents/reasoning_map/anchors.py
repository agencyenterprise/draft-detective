"""Finding a map item's anchor in the report, and checking its text against it.

Matching is on a normalized form of both texts, so typography a model can't be
expected to copy exactly doesn't count: case, curly against straight quotes, dash
kinds, hyphens (a PDF breaks "development" and "long-term" alike at a line end),
runs of whitespace and line breaks, and Markdown emphasis and escapes. Everything
else must match: an anchor is a quote.
"""

import re

from pydantic import BaseModel, ConfigDict

_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})
_DROPPED = set("*_`\\")
# Hyphens and dashes between letters are dropped: a line-end break can't tell
# "develop-ment" from "long-term", and a dash between words leaves their spaces
# behind. Next to a digit they carry meaning (a minus sign, "10–20") and are kept,
# as "-".
_HYPHENS = set("-–—")


class Normalized(BaseModel):
    """A text's normalized form, with each of its characters' offset in the original."""

    model_config = ConfigDict(frozen=True)

    text: str
    origin: list[int]


def normalize(text: str) -> Normalized:
    out: list[str] = []
    origin: list[int] = []
    joined = False  # just after a dash whose following whitespace is dropped
    for i, ch in enumerate(text):
        if ch in _HYPHENS and _numeric(text, i):
            # A minus sign or a range: "10–20", "10 – 20" and "10 –\n20" alike.
            if out and out[-1] == " ":
                out.pop()
                origin.pop()
            out.append("-")
            origin.append(i)
            joined = True
            continue
        if ch in _HYPHENS:
            # A line-end hyphen joins the next line only when it continues the word
            # ("develop-\nment", "COVID-\n19"): before a capital, the next line is
            # something else, such as a caption after a page break.
            nxt = text[i + 2 : i + 3]
            joined = text[i + 1 : i + 2] == "\n" and (nxt.islower() or nxt.isdigit())
            continue
        if ch in _DROPPED:
            continue
        if joined and ch.isspace():
            continue
        joined = False
        if ch.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                origin.append(i)
            continue
        # Lowercasing can give more than one character ("İ"): each keeps this offset.
        for lowered in ch.translate(_QUOTES).lower():
            out.append(lowered)
            origin.append(i)
    if out and out[-1] == " ":
        out.pop()
        origin.pop()
    return Normalized(text="".join(out), origin=origin)


def _numeric(text: str, i: int) -> bool:
    """Whether the hyphen or dash at ``i`` belongs to a number: a minus sign or a
    range ("-2", "10–20", "10 – 20"), so a digit follows and no letter is glued to it
    ("COVID-19" is a word's hyphen)."""

    after = text[i + 1 : i + 4].lstrip()[:1]
    return after.isdigit() and not text[i - 1 : i].isalpha()


def comparable(text: str) -> str:
    return normalize(text).text


class Located(BaseModel):
    """Where an anchor sits: its 1-indexed first and last lines, and the offset of its
    first character (to order items that start on the same line)."""

    start: int
    end: int
    offset: int


def locate(
    anchor: str,
    report: str,
    report_norm: Normalized | None = None,
    section: str | None = None,
) -> Located | None:
    """Where the anchor sits in the report, or None.

    Trailing punctuation and quotes on the anchor are ignored, so an anchor that ends
    a sentence the report continues with a footnote marker still matches. When the
    report says the same words more than once (a summary repeating its conclusions),
    the anchor resolves to the occurrence under ``section``, the heading the item
    names, as a heading line of the report.
    """

    needle = comparable(anchor).strip(" .,;:\"'")
    if not needle:
        return None
    norm = report_norm or normalize(report)
    # Whole words and numbers only: "2 percent" must not match inside "12 percent".
    head = r"(?<!\w)" if re.match(r"\w", needle) else ""
    tail = r"(?!\w)" if re.search(r"\w$", needle) else ""
    bounded = f"{head}{re.escape(needle)}{tail}"
    found = {
        norm.origin[m.start()]: norm.origin[m.end() - 1]
        for m in re.finditer(bounded, norm.text)
    }
    if not found:
        return None
    start = _under_heading(found, report, section)
    end = found[start]
    return Located(
        start=report.count("\n", 0, start) + 1,
        end=report.count("\n", 0, end) + 1,
        offset=start,
    )


def _under_heading(hits: dict[int, int], report: str, section: str | None) -> int:
    """Of several places, the one whose nearest preceding heading line names
    ``section``; the first place when no such heading precedes any of them.

    Only lines that start with the section's name count as its heading, so a table
    caption or a sentence that merely mentions the words doesn't."""

    heading = _words(section or "")
    first = min(hits)
    if len(hits) == 1 or not heading:
        return first
    # Each line on its own: a blank line before a heading must not read as one.
    lines = [(m.start(), m.group(0)) for m in re.finditer(r"[^\n]*", report)]
    headings = [
        s for s, line in lines if line.strip() and _words(line).startswith(heading)
    ]

    def rank(at: int) -> tuple[bool, int, bool, int]:
        # A hit on a heading line of its own (a table's caption, for a title anchored
        # to itself) ranks first. Among those, and among the rest, the nearest heading
        # on an earlier line decides: the caption, which the List of Tables entry
        # precedes, beats that entry.
        own_line = report.rfind("\n", 0, at) + 1
        before = [h for h in headings if h < own_line]
        gap = at - before[-1] if before else len(report)
        # The hit is part of the heading itself only when it ends inside it, as
        # "Rent Burden" does in "Table 3. Rent Burden": a summary line that opens
        # with the section's words and goes on doesn't count.
        lead_in = own_line in headings
        opens = lead_in and heading.startswith(_words(report[own_line : hits[at] + 1]))
        # With no heading line to go by, a line that opens with the section's words
        # (a run-in head, a caption whose section gives only its number) wins.
        return not opens, gap, not lead_in, at

    return min(hits, key=rank)


def _words(text: str) -> str:
    """A line or a section name as its words alone, for telling headings apart:
    "Table 3, Rent burden" and "## Table 3. Rent Burden" are the same heading."""

    return " ".join(re.sub(r"[^\w]+", " ", comparable(text)).split())


_EDIT = re.compile(r"\[[^\]]*\]|…|\.\.\.")


def unquoted_fragments(text: str, anchor: str) -> list[str]:
    """The stretches of an item's text, between its [bracketed] edits and "…" cuts,
    that its anchor doesn't hold in the same order: words added outside brackets,
    or quoted pieces rearranged around a cut."""

    held = comparable(anchor)
    missing, pos = [], 0
    for part in _EDIT.split(text):
        fragment = comparable(part).strip(" .,;:\"'()")
        if not re.search(r"\w", fragment):
            continue
        at = held.find(fragment, pos)
        if at < 0:
            missing.append(part.strip())
        else:
            pos = at + len(fragment)
    return missing
