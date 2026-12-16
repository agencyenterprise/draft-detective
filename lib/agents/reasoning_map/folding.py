"""A converted report's text as a model copying its words would write them.

Before matching, the report and an anchor are folded alike (``fold``): characters
printed alike read as one form, a soft hyphen goes with the line break after it, and
the marks a converter adds around the words (footnote markers, table cell borders and
separator rows, HTML tags) read as nothing, or as the space between cells.
"""

import re

# Characters printed alike that extraction keeps as the file had them and a model
# copying them may not, read as one form before anything else (``fold``). Only these:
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
# nothing either way (``fold``).
_NOISE = re.compile(
    # A Word footnote as the converter links it ("items.[[3]](#footnote-4) Rather"),
    # and a Markdown one ("[^3]").
    r"\[\[\d+\]\]\(#[^)\s]*\)|\[\^[^\]\s]+\]"
    # A note number set in superscript after a word ("rent¹²"); after a digit, another
    # superscript digit or a superscript sign, it is an exponent ("10²", "10¹²",
    # "10⁻³") and stays.
    r"|(?<=[^\d\s⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺])(?:[⁰¹²³⁴⁵⁶⁷⁸⁹]+|<sup>[\d,\s]+</sup>)"
    # A Markdown heading's marker, so a title split over a number line and a heading
    # ("TABLE 3.1" over "## Survey Results") reads as one.
    r"|^[ \t]*#{1,6}[ \t]+"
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


def fold(text: str) -> tuple[str, list[int]]:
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


def without_marks(text: str) -> str:
    """Text a model wrote, with the converter's marks it may have copied gone, as
    ``fold`` reads them: an item's quote may keep a footnote marker."""

    return _TAGS.sub(" ", _NOISE.sub("", text))
