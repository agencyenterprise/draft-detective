"""An image fact (``kind: image``): the values a figure's image prints as labels,
which the report's text doesn't repeat.

Code can't read the image, so it doesn't check those numbers: the fact's map-check
looks at the figure itself. Code checks what it can see in the text: that the
figure is numbered, that its image is printed with it, and that the report's text
refers to it by that number, outside its own caption.
"""

import re
from collections.abc import Iterable

from lib.agents.reasoning_map.printed import CAPTION
from lib.agents.reasoning_map.schema import LABEL_NUMBER, Fact

# How far from its title a figure's image is looked for, in lines, either way: a
# converter puts it just before or just after the caption, with a blank line or two.
IMAGE_REACH = 6
# An image the agents can view: Markdown image syntax with a source. A converter's
# placeholder ("<!-- image -->") marks where one was, but there is nothing to look at.
IMAGE = re.compile(r"^!\[[^\]]*\]\([^)\s]+[^)]*\)$")


def image_problems(fact: Fact, report: str, first: int, last: int) -> list[str]:
    """What keeps an image fact from standing: the figure's title runs from line
    ``first`` to ``last``."""

    if not fact.label:
        return [
            f'{fact.id}: an image fact names its figure in "label", and the report '
            "has to number the figure, so that its text can refer to it. Otherwise quote "
            "the sentence in the body that reports the values, or leave the fact out."
        ]
    lines = report.split("\n")
    problems = []
    if not _has_image(lines, first - 1, last - 1):
        problems.append(
            f"{fact.id}: an image fact, but no image is printed with {fact.label}. "
            "Report only what its caption and the text around it print."
        )
    if not _referred_to(lines, fact.label, first - 1, last - 1):
        problems.append(
            f"{fact.id}: the report's text never refers to {fact.label}, so a value "
            "read from its image has nothing in the text to stand on. Quote the "
            "sentence that reports the values, or leave the fact out."
        )
    return problems


def _has_image(lines: list[str], first: int, last: int) -> bool:
    """Whether an image is printed with the figure: within ``IMAGE_REACH`` lines of its
    title, and before the next caption either way, which starts another figure's."""

    before = reversed(lines[max(0, first - IMAGE_REACH) : first])
    after = lines[last + 1 : last + 1 + IMAGE_REACH]
    return _image_first(before) or _image_first(after)


def _image_first(lines: Iterable[str]) -> bool:
    for line in lines:
        text = line.strip()
        if IMAGE.match(text):
            return True
        if CAPTION.match(text):
            return False
    return False


def _referred_to(lines: list[str], label: str, first: int, last: int) -> bool:
    """Whether the report's body names the figure: "Figure 1 gives…", "Fig. 1",
    "Figures 1 and 2", "Figs. 1–3". Its own title, every caption (a list of figures,
    another figure's "Figure 2. Compared with Figure 1") and the alt text of an
    image don't count."""

    def body(i: int, line: str) -> bool:
        text = line.strip()
        # A caption names its figure ("Figure 1. Title"); prose goes on ("Figure 1 shows").
        return not (first <= i <= last or IMAGE.match(text) or CAPTION.match(text))

    return any(_names(line, label) for i, line in enumerate(lines) if body(i, line))


# A hyphen is part of a number ("Figure 2-1"), so it isn't a separator: a list's
# "1-3" is one item, read as a range below only when the label doesn't number that way.
_SEPARATOR = r"\s*(,|and|&|to|–|—)\s*"
_RANGE = {"to", "–", "—"}
_HYPHEN_RANGE = re.compile(r"(\d+)-(\d+)")


def _names(line: str, label: str) -> bool:
    """Whether ``line`` names ``label``'s figure, alone or in a list or range."""

    word, _, number = label.rpartition(" ")
    prefix = (
        r"fig(?:ure)?s?\.?" if word.lower() == "figure" else rf"{re.escape(word)}s?"
    )
    mention = re.compile(
        rf"\b{prefix}\s+({LABEL_NUMBER}(?:{_SEPARATOR}{LABEL_NUMBER})*)(?![\d.-]*\d)",
        re.I,
    )
    return any(_lists(m.group(1), number) for m in mention.finditer(line))


def _lists(listed: str, number: str) -> bool:
    """Whether a list of figure numbers names ``number``: "1, 2 and 4" and "1–3" both
    name 2. A range is read by its ends, never spelled out, so any range costs the same."""

    parts = re.split(_SEPARATOR, listed)
    items, separators = parts[::2], parts[1::2]
    if number.lower() in {item.lower() for item in items}:
        return True
    if not number.isdigit():
        return False
    spans = [
        (low, high)
        for low, sep, high in zip(items, separators, items[1:], strict=False)
        if sep in _RANGE
    ]
    spans += [(m[1], m[2]) for item in items if (m := _HYPHEN_RANGE.fullmatch(item))]
    return any(
        _small(low) and _small(high) and int(low) <= int(number) <= int(high)
        for low, high in spans
    )


def _small(text: str) -> bool:
    """A figure number short enough to compare as an integer."""

    return text.isdigit() and len(text) <= 6
