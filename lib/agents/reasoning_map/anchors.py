"""Finding a map item's anchor in the report, and checking its text against it.

Matching is on a normalized form of both texts, so typography a model can't be
expected to copy exactly doesn't count: case, curly against straight quotes, dash
kinds, runs of whitespace and line breaks, Markdown emphasis and escapes, and words
a PDF hyphenated across lines. Everything else must match: an anchor is a quote.
"""

import re

from pydantic import BaseModel, ConfigDict

_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
_DROPPED = set("*_`\\")


class Normalized(BaseModel):
    """A text's normalized form, with each of its characters' offset in the original."""

    model_config = ConfigDict(frozen=True)

    text: str
    origin: list[int]


def normalize(text: str) -> Normalized:
    out: list[str] = []
    origin: list[int] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        # "develop-\nment": a word a PDF hyphenated at a line break.
        if ch == "-" and i + 2 < n and text[i + 1] == "\n" and text[i + 2].islower():
            i += 2
            continue
        if ch in _DROPPED:
            i += 1
            continue
        if ch.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                origin.append(i)
            i += 1
            continue
        out.append(ch.translate(_QUOTES).lower())
        origin.append(i)
        i += 1
    if out and out[-1] == " ":
        out.pop()
        origin.pop()
    return Normalized(text="".join(out), origin=origin)


def comparable(text: str) -> str:
    return normalize(text).text


def locate(
    anchor: str,
    report: str,
    report_norm: Normalized | None = None,
    section: str | None = None,
) -> tuple[int, int] | None:
    """The 1-indexed first and last lines of the report the anchor covers, or None.

    Trailing punctuation and quotes on the anchor are ignored, so an anchor that ends
    a sentence the report continues with a footnote marker still matches. When the
    report says the same words more than once (a summary repeating its conclusions),
    the anchor resolves to the occurrence under ``section``, the heading the item
    names: the one its nearest preceding mention of that heading belongs to.
    """

    needle = comparable(anchor).strip(" .,;:\"'")
    if not needle:
        return None
    norm = report_norm or normalize(report)
    hits = [m.start() for m in re.finditer(re.escape(needle), norm.text)]
    if not hits:
        return None
    at = _under_section(hits, norm.text, comparable(section or "").strip(" .,;:"))
    start = norm.origin[at]
    end = norm.origin[at + len(needle) - 1]
    return report.count("\n", 0, start) + 1, report.count("\n", 0, end) + 1


def _under_section(hits: list[int], text: str, heading: str) -> int:
    """Of several places, the one whose preceding mention of ``heading`` is nearest;
    the first place when the heading is never mentioned before any of them."""

    if len(hits) == 1 or not heading:
        return hits[0]

    def gap(at: int) -> int:
        before = text.rfind(heading, 0, at)
        return at - before if before >= 0 else len(text)

    return min(hits, key=lambda at: (gap(at), at))


_EDIT = re.compile(r"\[[^\]]*\]|…|\.\.\.")


def unquoted_fragments(text: str, anchor: str) -> list[str]:
    """The stretches of an item's text, between its [bracketed] edits and "…" cuts,
    that its anchor doesn't contain. Stretches under three words are skipped: they
    are joins ("and", "the") more than quotes."""

    held = comparable(anchor)
    missing = []
    for part in _EDIT.split(text):
        fragment = comparable(part).strip(" .,;:\"'()")
        if len(fragment.split()) >= 3 and fragment not in held:
            missing.append(part.strip())
    return missing
