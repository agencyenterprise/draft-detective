"""Checking a table's or figure's fact against what the report prints with it.

Such a fact is a sentence of the mapper's own, anchored to the table's or figure's
title, so its words can't be checked as a quote. Its numbers can: each must be printed
with the table (its rows, the paragraph that introduces it, its notes) or, for a
figure, with its caption, notes and the paragraphs around it. A figure's image isn't
in the converted report, so a number read off a chart can't be told from one made up.
"""

import re
from decimal import Decimal

from lib.agents.reasoning_map.schema import Fact

# How far past its title a table or figure is read, at most, when nothing ends it.
MAX_LINES = 120

# A number as written: "1,666", "0.64", ".64", "41" (in "41%"). Not the digits of a
# word or a label's part ("N95", "A.1").
_NUMBER = re.compile(r"(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?|(?<![\w.\d])\.\d+")
_BRACKETS = re.compile(r"\[[^\]]*\]")
_HEADING = re.compile(r"^#{1,6}\s")
# Another table's or figure's title ends this one: "Table 3. Rents", "Figure 2:".
_CAPTION = re.compile(
    r"^\W*(?:Table|Figure|Exhibit|Chart)\s+[A-Z]?[\d.]*\d[a-z]?\W*(?:[.:—–-]\s|$)", re.I
)
_NOTE = re.compile(r"^\W*(?:notes?|sources?)\b\W*:", re.I)
# Where a converter left an image: "<!-- image -->", "![Figure 1](…)". Read as a blank
# line, so a figure's caption still reaches its source line and the text after it.
_IMAGE = re.compile(r"^(?:<!--.*?-->|!\[[^\]]*\]\([^)]*\))$")


def _blank(line: str) -> bool:
    text = line.strip()
    return not text or bool(_IMAGE.match(text))


def unprinted(fact: Fact, report: str, line: int) -> list[str]:
    """The numbers in ``fact``'s text the report doesn't print with its table or
    figure, whose title is on ``line``, as the text writes them. A number in
    [brackets] is scope taken from elsewhere: it need only be in the report."""

    lines = report.split("\n")
    nearby = _values(
        _with_table(lines, line - 1)
        if fact.kind == "table"
        else _with_figure(lines, line - 1)
    )
    anywhere: set[Decimal] | None = None
    missing = []
    for part, bracketed in _parts(fact.text):
        for number in _NUMBER.findall(part):
            if _value(number) in nearby:
                continue
            if bracketed:
                anywhere = anywhere if anywhere is not None else _values(lines)
                if _value(number) in anywhere:
                    continue
            missing.append(number)
    return missing


def _parts(text: str) -> list[tuple[str, bool]]:
    """The text's stretches, each marked whether it is inside [brackets]."""

    parts, at = [], 0
    for m in _BRACKETS.finditer(text):
        parts += [(text[at : m.start()], False), (m.group(0), True)]
        at = m.end()
    return [*parts, (text[at:], False)]


def _value(number: str) -> Decimal:
    # Equal values compare equal however they are printed: "0.40" and ".4".
    return Decimal(number.replace(",", ""))


def _values(lines: list[str]) -> set[Decimal]:
    return {_value(n) for line in lines for n in _NUMBER.findall(line)}


def _paragraph_before(lines: list[str], i: int) -> list[str]:
    j = i - 1
    while j >= 0 and _blank(lines[j]):
        j -= 1
    start = j
    while start > 0 and not _blank(lines[start - 1]):
        start -= 1
    return lines[start : j + 1] if j >= 0 else []


def _ends(text: str) -> bool:
    return bool(_HEADING.match(text) or _CAPTION.match(text))


def _with_table(lines: list[str], i: int) -> list[str]:
    """A table: the paragraph that introduces it, its title, and its rows and notes,
    up to the first other text after them. A table flattened to plain lines (as a PDF
    converts) runs to the next heading or title."""

    out, rows = [*_paragraph_before(lines, i), lines[i]], False
    for line in lines[i + 1 : i + 1 + MAX_LINES]:
        text = line.strip()
        if _ends(text):
            break
        if text.startswith(("|", "<")):
            rows = True
        elif rows and text and not _NOTE.match(text):
            break
        out.append(line)
    return out


def _with_figure(lines: list[str], i: int) -> list[str]:
    """A figure: its caption, the paragraph before it, its notes and sources, and the
    first paragraph after them."""

    out = [*_paragraph_before(lines, i), lines[i]]
    paragraph = False  # inside the first paragraph that isn't a note
    for line in lines[i + 1 : i + 1 + MAX_LINES]:
        text = line.strip()
        if _blank(line):
            if paragraph:
                break
            continue
        if _ends(text):
            break
        paragraph = paragraph or not _NOTE.match(text)
        out.append(line)
    return out
