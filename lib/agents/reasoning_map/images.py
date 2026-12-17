"""An image fact (``kind: image``): the values a figure's image prints as labels,
which the report's text doesn't repeat.

Code can't read the image, so it doesn't check those numbers: the fact's map-check
looks at the figure itself. Code checks what it can see in the text: that the
figure is numbered, that its image is printed with it, and that the report's text
refers to it by that number, outside its own caption.
"""

import re

from lib.agents.reasoning_map.printed import CAPTION
from lib.agents.reasoning_map.schema import Fact, title_label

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
    start = max(0, first - IMAGE_REACH)
    near = lines[start : last + 1 + IMAGE_REACH]
    return any(IMAGE.match(line.strip()) for line in near)


def _referred_to(lines: list[str], label: str, first: int, last: int) -> bool:
    """Whether the report's body names the figure: "Figure 1 gives…". Its own title,
    any other caption-like line opening with it (a list of figures), and the alt
    text of an image don't count."""

    mention = re.compile(rf"\b{re.escape(label)}(?![\d.]*\d)", re.I)

    def body(i: int, line: str) -> bool:
        text = line.strip()
        if first <= i <= last or IMAGE.match(text):
            return False
        # A caption names its figure ("Figure 1. Title"); prose goes on ("Figure 1 shows").
        caption = (
            CAPTION.match(text) and (title_label(text) or "").lower() == label.lower()
        )
        return not caption

    return any(mention.search(line) for i, line in enumerate(lines) if body(i, line))
