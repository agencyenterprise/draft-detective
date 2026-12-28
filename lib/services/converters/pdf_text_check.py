"""Count the lines of a PDF's own text that a conversion left out."""

import html
import re
from collections import Counter

_NOT_LETTERS_RE = re.compile(r"[\W\d_]+")
_IMAGE_RE = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")
_HTML_TAG_RE = re.compile(r"</?[a-z][^>]*>")

# Shorter lines are mostly table cells, captions and page furniture.
_MIN_LINE_CHARS = 45
_MIN_LINE_LETTERS = 20

# A line printed this many times is a running header, meant to be dropped.
_RUNNING_HEADER_REPEATS = 3


def count_lost_lines(markdown: str, pdf_text: str) -> int:
    """How many body lines of ``pdf_text`` are missing from ``markdown``.

    Compares letters only, so spacing, hyphenation and markup don't matter. A
    line counts as present when any of three pieces of it is found, since a
    footnote marker or a page break can interrupt it.
    """
    without_tags = _HTML_TAG_RE.sub("", _IMAGE_RE.sub("", markdown))
    converted = _letters(html.unescape(without_tags))
    seen: Counter[str] = Counter()
    missing: list[str] = []
    for line in pdf_text.splitlines():
        letters = _letters(line)
        is_contents_entry = "...." in line
        if (
            is_contents_entry
            or len(line.strip()) < _MIN_LINE_CHARS
            or len(letters) < _MIN_LINE_LETTERS
        ):
            continue
        seen[letters] += 1
        size = len(letters) // 3
        starts = (2, size, 2 * size - 3)
        if not any(letters[start : start + size] in converted for start in starts):
            missing.append(letters)
    return sum(seen[letters] < _RUNNING_HEADER_REPEATS for letters in missing)


def _letters(text: str) -> str:
    return _NOT_LETTERS_RE.sub("", text).lower()
