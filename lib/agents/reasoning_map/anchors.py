"""Finding a map item's anchor in the report, and checking its text against it.

Matching is on a normalized form of both texts, so typography a model can't be
expected to copy exactly doesn't count: case, curly against straight quotes, dash
kinds, runs of whitespace and line breaks, Markdown emphasis and escapes, and words
a PDF hyphenated across lines. Everything else must match: an anchor is a quote.
"""

import re
from dataclasses import dataclass

_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
_DROPPED = set("*_`\\")


@dataclass(frozen=True)
class Normalized:
    """A text's normalized form, with each of its characters' offset in the original."""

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
    return Normalized("".join(out), origin)


def comparable(text: str) -> str:
    return normalize(text).text


def locate(
    anchor: str, report: str, report_norm: Normalized | None = None
) -> tuple[int, int] | None:
    """The 1-indexed first and last lines of the report the anchor covers, or None.

    Trailing punctuation and quotes on the anchor are ignored, so an anchor that ends
    a sentence the report continues with a footnote marker still matches.
    """

    needle = comparable(anchor).strip(" .,;:\"'")
    if not needle:
        return None
    norm = report_norm or normalize(report)
    at = norm.text.find(needle)
    if at < 0:
        return None
    start = norm.origin[at]
    end = norm.origin[at + len(needle) - 1]
    return report.count("\n", 0, start) + 1, report.count("\n", 0, end) + 1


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
