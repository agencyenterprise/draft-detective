"""Checking a table's or figure's fact against what the report prints with it.

Such a fact is a sentence of the mapper's own, anchored to the table's or figure's
title, so its words can't be checked as a quote. Its numbers can: each must be printed
with the table (its rows, the paragraph that introduces it, its notes) or, for a
figure, with its caption, notes and the paragraphs around it. A figure's image isn't
in the converted report, so a number read off a chart can't be told from one made up.
"""

import re
from decimal import Decimal, InvalidOperation, Overflow, localcontext

from lib.agents.reasoning_map.folding import without_marks
from lib.agents.reasoning_map.schema import LABEL_NUMBER, Fact

# How far past its title a table or figure is read, at most, when nothing ends it.
MAX_LINES = 120

# A number as written, with its sign: "1,666", "0.64", ".64", "-0.26", "41" (in
# "41%"). Not the digits of a word or a label's part ("N95", "A.1", "COVID-19"'s sign).
_NUMBER = re.compile(
    r"(?<![\w.])[-−]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)"
    # An exponent is part of the value: "1e-5", "10²", "10⁻³".
    r"(?:[eE][-+−]?\d+(?![\w.])|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?"
)
_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_POWER = re.compile(r"[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+$")
# A number spelled out, two to ninety-nine: a count the mapper made ("nine of 27") is
# checked like one in digits. "One" and "zero" read too often as words.
_UNITS = "two three four five six seven eight nine".split()
_SMALL = {
    **{w: n for n, w in enumerate(_UNITS, start=2)},
    **{
        w: n
        for n, w in enumerate(
            "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(),
            start=10,
        )
    },
}
_TENS = {
    w: n
    for n, w in zip(
        range(20, 100, 10),
        "twenty thirty forty fifty sixty seventy eighty ninety".split(),
        strict=True,
    )
}
_WORD = re.compile(
    rf"\b(?:({'|'.join(_TENS)})(?:[- ]({'|'.join(['one', *_UNITS])}))?|({'|'.join(_SMALL)}))\b",
    re.IGNORECASE,
)
_BRACKETS = re.compile(r"\[[^\]]*\]")
# A table's or figure's number names it, not a value: "Table 2" prints no 2.
_REFERENCE = re.compile(
    r"\b(?:Table|Figure|Exhibit|Chart)s?\s+[A-Z]?[\d.]*\d[a-z]?\b", re.I
)
_HEADING = re.compile(r"^#{1,6}\s")
# Another table's or figure's title ends this one: "Table 3. Rents", "Figure 2:".
# The number is followed by punctuation, the end of the line, or a capitalized title
# ("TABLE 1.2 Other Results"); prose that cites a table ("Table 2 shows…") goes on in
# lowercase and doesn't end anything.
CAPTION = re.compile(
    rf"^\W*(?i:table|figure|exhibit|chart)\s+{LABEL_NUMBER}\W*(?:[.:—–-]\s|$|\s+[A-Z])"
)
_NOTE = re.compile(r"^\W*(?:notes?|sources?)\b\W*:", re.I)
# Where a converter left an image: "<!-- image -->", "![Figure 1](…)". Read as a blank
# line, so a figure's caption still reaches its source line and the text after it.
IMAGE = re.compile(r"^(?:<!--.*?-->|!\[[^\]]*\]\([^)]*\))$")


def _blank(line: str) -> bool:
    text = line.strip()
    return not text or bool(IMAGE.match(text))


def unprinted(fact: Fact, report: str, first: int, last: int) -> list[str]:
    """The numbers in ``fact``'s text the report doesn't print with its table or
    figure, whose title runs from line ``first`` to ``last``, as the text writes them.
    A number in [brackets] is scope taken from elsewhere: it need only be in the report."""

    lines = report.split("\n")
    read = _with_table if fact.kind == "table" else _with_figure
    nearby = _values(read(lines, first - 1, last - 1))
    anywhere: set[Decimal] | None = None
    missing = []
    # A footnote link copied into the text ("41%[[7]](#footnote-6)") holds brackets of
    # its own: it goes before the text is split at its [bracketed] scope.
    for part, bracketed in _parts(without_marks(fact.text)):
        for written, value in _numbers(part):
            if value in nearby:
                continue
            if bracketed:
                anywhere = anywhere if anywhere is not None else _values(lines)
                if value in anywhere:
                    continue
            missing.append(written)
    return missing


def _parts(text: str) -> list[tuple[str, bool]]:
    """The text's stretches, each marked whether it is inside [brackets]."""

    parts, at = [], 0
    for m in _BRACKETS.finditer(text):
        parts += [(text[at : m.start()], False), (m.group(0), True)]
        at = m.end()
    return [*parts, (text[at:], False)]


def _numbers(text: str) -> list[tuple[str, Decimal]]:
    """Each number in the text, as written and as a value. Equal values compare equal
    however they are printed: "0.40" and ".4", "1,666" and "1666", "nine" and "9"."""

    # A footnote's marker or link ("41%[[7]](#footnote-6)") prints no value.
    text = without_marks(_REFERENCE.sub(" ", text))
    found = [(n, _value(n)) for n in _NUMBER.findall(text)]
    for m in _WORD.finditer(text):
        tens, unit, small = (g.lower() if g else g for g in m.groups())
        # A tens word adds its unit, "one" included ("forty-one"), though "one" alone
        # isn't read as a number.
        if small:
            value = _SMALL[small]
        else:
            value = _TENS[tens] + (_SMALL.get(unit, 1) if unit else 0)
        found.append((m.group(0), Decimal(value)))
    return found


def _value(number: str) -> Decimal:
    plain = number.replace(",", "").replace("−", "-")
    exponent = _POWER.search(plain)
    if not exponent:
        return Decimal(plain)  # "1,666", "-0.4", "1e-5"
    # "10²" is a hundred, "10⁻³" a thousandth. A power that has no value ("0⁰", often
    # typed for a degree sign) or runs out of range reads as its base, without raising.
    base = Decimal(plain[: exponent.start()])
    with localcontext() as context:
        context.traps[InvalidOperation] = context.traps[Overflow] = False
        power = base ** int(exponent.group(0).translate(_SUPERSCRIPT))
    return power if power.is_finite() else base


def _values(lines: list[str]) -> set[Decimal]:
    return {value for line in lines for _, value in _numbers(line)}


def _paragraph_before(lines: list[str], i: int) -> list[str]:
    j = i - 1
    while j >= 0 and _blank(lines[j]):
        j -= 1
    start = j
    while start > 0 and not _blank(lines[start - 1]):
        start -= 1
    paragraph = lines[start : j + 1] if j >= 0 else []
    # Only prose introduces the table: not the rows, title or notes of the one before.
    if any(
        _ends(t) or _NOTE.match(t) or t.startswith(("|", "<"))
        for t in (line.strip() for line in paragraph)
    ):
        return []
    return paragraph


def _ends(text: str) -> bool:
    return bool(_HEADING.match(text) or CAPTION.match(text))


def _with_table(lines: list[str], i: int, title_end: int) -> list[str]:
    """A table: the paragraph that introduces it, its title, and its rows and notes,
    up to the first other text after them. A table flattened to plain lines (as a PDF
    converts) runs to the next heading or title."""

    # The whole title, which may span lines ("TABLE 3.1" over "## Survey Results").
    out, rows = [*_paragraph_before(lines, i), *lines[i : title_end + 1]], False
    note = False  # inside a note or source, whose lines may wrap
    for line in lines[title_end + 1 : title_end + 1 + MAX_LINES]:
        text = line.strip()
        if _ends(text):
            break
        if not text:
            note = False
        elif _NOTE.match(text):
            note = True
        elif text.startswith(("|", "<")):
            rows = True
        elif rows and not note:
            break
        out.append(line)
    return out


def _with_figure(lines: list[str], i: int, title_end: int) -> list[str]:
    """A figure: its caption, the paragraph before it, its notes and sources, and the
    first paragraph after them."""

    out = [*_paragraph_before(lines, i), *lines[i : title_end + 1]]
    paragraph = False  # inside the first paragraph that isn't a note
    note = False  # inside a note or source, whose lines may wrap
    for line in lines[title_end + 1 : title_end + 1 + MAX_LINES]:
        text = line.strip()
        if _blank(line):
            if paragraph:
                break
            note = False
            continue
        if _ends(text):
            break
        if _NOTE.match(text):
            note = True
        elif not note:
            paragraph = True
        out.append(line)
    return out
