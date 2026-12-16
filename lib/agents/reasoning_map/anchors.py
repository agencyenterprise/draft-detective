"""Finding a map item's anchor in the report, and checking its text against it.

Matching is on a normalized form of both texts, so typography a model can't be
expected to copy exactly doesn't count: case, curly against straight quotes, dash
kinds, hyphens (a PDF breaks "development" and "long-term" alike at a line end),
runs of whitespace and line breaks, Markdown emphasis and escapes, the forms
Unicode has for a few characters (ligatures, "…", space, hyphen and minus
characters, soft hyphens), and the marks a converter adds around the words
(footnote markers, table cell borders, HTML tags). Everything else must match: an
anchor is a quote.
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
# Characters printed alike that extraction keeps as the file had them and a model
# copying them may not, read as one form before anything else (``_fold``). Only these:
# a wider fold (Unicode's NFKC) would also read "10²" as "102" and "1½" as "11⁄2".
_FORMS = {
    **dict.fromkeys("\u2010\u2011\u2212", "-"),  # hyphens and the minus sign
    "\u2012": "–",  # figure dash
    **{chr(c): " " for c in (0xA0, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000)},
    "…": "...",
    "ﬀ": "ff",
    "ﬁ": "fi",
    "ﬂ": "fl",
    "ﬃ": "ffi",
    "ﬄ": "ffl",
    "ﬅ": "st",
    "ﬆ": "st",
}
# A table's cell borders read as the space between cells, so a row's words match as
# a model copies them ("Posterior 0.39 550").
_FORMS["|"] = " "
# Marks a converter adds that a model copying the words leaves out, or keeps, read as
# nothing either way (``_fold``).
_NOISE = re.compile(
    # A Word footnote as the converter links it ("items.[[3]](#footnote-4) Rather"),
    # and a Markdown one ("[^3]").
    r"\[\[\d+\]\]\(#[^)\s]*\)|\[\^[^\]\s]+\]"
    # A note number set in superscript after a word ("rent¹²"); after a digit, or
    # another superscript digit, it is an exponent ("10²", "10¹²") and stays.
    r"|(?<=[^\d\s⁰¹²³⁴⁵⁶⁷⁸⁹])(?:[⁰¹²³⁴⁵⁶⁷⁸⁹]+|<sup>[\d,\s]+</sup>)"
    # A Markdown table's separator row ("| --- | :---: |").
    r"|^[ \t]*\|?(?:[ \t]*:?-{3,}:?[ \t]*\|)+[ \t]*(?::?-{3,}:?[ \t]*)?$"
    # Inline formatting, inside a word or beside its punctuation ("<strong>rose</strong>,"),
    # and a superscript or subscript not set after a digit.
    r"|</?(?:span|b|i|em|strong|u|a)\b[^<>\n]*>|(?<!\d)</?su[pb]\b[^<>\n]*>",
    re.MULTILINE | re.IGNORECASE,
)
# The tags of an HTML table read as a space, like a cell border, and so does an
# exponent's after its digit ("10<sup>2</sup>" isn't "102").
_TAGS = re.compile(
    r"</?(?:table|thead|tbody|tfoot|tr|td|th|caption|br|p|div)\b[^<>\n]*>|(?<=\d)</?su[pb]\b[^<>\n]*>",
    re.IGNORECASE,
)
# A soft hyphen only marks where a word may break: it and the line break after it go,
# whatever the case of the letter that follows.
_SOFT_HYPHEN = "\u00ad"


class Normalized(BaseModel):
    """A text's normalized form, with each of its characters' offset in the original."""

    model_config = ConfigDict(frozen=True)

    text: str
    origin: list[int]


def _fold(text: str) -> tuple[str, list[int]]:
    """The text with each of ``_FORMS`` in its plain form, and soft hyphens and
    ``_NOISE`` gone, ``_TAGS`` read as spaces, and each character's offset in
    ``text``."""

    noise = {i for m in _NOISE.finditer(text) for i in range(m.start(), m.end())}
    tags = [m for m in _TAGS.finditer(text) if m.start() not in noise]
    dropped = noise | {i for m in tags for i in range(m.start(), m.end())}
    spaced = {m.start() for m in tags}
    out: list[str] = []
    origin: list[int] = []
    broken = False  # just after a soft hyphen: the line break that follows goes too
    for i, ch in enumerate(text):
        if i in dropped:
            if i in spaced:
                out.append(" ")
                origin.append(i)
            continue
        if ch == _SOFT_HYPHEN or (broken and ch.isspace()):
            broken = True
            continue
        broken = False
        folded = _FORMS.get(ch, ch)
        out.extend(folded)
        origin.extend([i] * len(folded))
    return "".join(out), origin


def normalize(text: str) -> Normalized:
    text, at = _fold(text)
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
            origin.append(at[i])
            joined = True
            continue
        if ch in _HYPHENS:
            if _joins(text, i):
                joined = True
            elif out and out[-1] != " ":
                # Anything else separates words: "pre-COVID" and "pre-\nCOVID" both
                # read "pre covid", "percent—the" reads "percent the", and a caption
                # after a page break inside a word ("pan-\nTable 3") stays apart.
                out.append(" ")
                origin.append(at[i])
            continue
        if ch in _DROPPED:
            continue
        if joined and ch.isspace():
            continue
        joined = False
        if ch.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                origin.append(at[i])
            continue
        # Lowercasing can give more than one character ("İ"): each keeps this offset.
        for lowered in ch.translate(_QUOTES).lower():
            out.append(lowered)
            origin.append(at[i])
    if out and out[-1] == " ":
        out.pop()
        origin.pop()
    return Normalized(text="".join(out), origin=origin)


def _joins(text: str, i: int) -> bool:
    """Whether the hyphen at ``i`` joins two parts of one word, which then read as
    one ("long-term", "long-\nterm" and "COVID-19" alike): a plain hyphen followed,
    on the same line or the next, by a lowercase letter or a digit. The same rule
    for both texts, whatever the line breaks, so a faithful copy always matches."""

    if text[i] != "-":
        return False
    after = text[i + 1 : i + 2]
    if after == "\n":
        after = text[i + 2 :].lstrip(" \t")[:1]
    return after.islower() or after.isdigit()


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

    def line_of(at: int) -> int:
        return report.rfind("\n", 0, at) + 1

    def opens(at: int) -> bool:
        # The hit is part of the heading itself only when it ends inside it, as
        # "Rent Burden" does in "Table 3. Rent Burden": a line that opens with the
        # section's words and goes on (a bold lead-in, a summary bullet) doesn't count.
        own = line_of(at)
        return own in headings and heading.startswith(
            _words(report[own : hits[at] + 1])
        )

    # A heading line that is itself a place the anchor sits in, past the heading's
    # words (a run-in head: "**Housing costs.** Rents rose…"), is that copy's own
    # line, not a heading for copies further on.
    holders = {line_of(at) for at in hits if not opens(at)}
    markers = [h for h in headings if h not in holders]

    def rank(at: int) -> tuple[bool, int, bool, int]:
        # A hit that is part of a heading (a table's caption, for a title anchored to
        # itself) ranks first. Then the nearest heading on an earlier line decides:
        # the caption, which the List of Tables entry precedes, beats that entry.
        # With no heading to go by, a line that opens with the section's words (a
        # run-in head, a caption named by its number) wins.
        own = line_of(at)
        # A hit on a heading line of its own (a caption) measures from every earlier
        # heading line, so the caption still beats the List of Tables entry; only
        # copies elsewhere skip run-in lines.
        before = [h for h in (headings if own in headings else markers) if h < own]
        gap = at - before[-1] if before else len(report)
        return not opens(at), gap, own not in headings, at

    return min(hits, key=rank)


def opens_with(text: str, prefix: str) -> bool:
    """Whether ``text`` starts with ``prefix``'s words: a title with its label
    ("Table 2. Rent Burden" with "Table 2")."""

    words, start = _words(text), _words(prefix)
    return bool(start) and (words == start or words.startswith(start + " "))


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
    # A footnote marker copied into the text ("[[1]](#footnote-2)") is no edit.
    text = _TAGS.sub(" ", _NOISE.sub("", text))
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
