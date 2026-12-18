"""An image fact (``kind: image``): the values a figure's image prints as labels, in a
figure the report's text refers to. Code can't read the image, so it checks what the
text shows instead: the figure is numbered, its image is there, and the text points
to it."""

from typing import Any

import pytest

from lib.agents.reasoning_map.checks import check_map
from lib.agents.reasoning_map.render import render_map
from lib.agents.reasoning_map.schema import ReasoningMap
from tests.unit.agents.reasoning_map.map_fixture import REPORT, a_map

IMAGE = "![](draftdetective://8109218e-fbe4-4a61-b9a6-f6bbc6625f2c?w=528&h=330)"
TITLE = "Figure 1. Rent Burden in 45 Cities"


def _figure(referred: bool = True, image: bool = True) -> str:
    return "\n".join(
        [
            "",
            "Figure 1 compares the regions." if referred else "The regions differ.",
            "",
            TITLE,
            "",
            IMAGE if image else "",
            "",
            "SOURCE: The 2024 survey.",
            "",
            "Rents kept rising after 2019.",
            "",
        ]
    )


def _fact(**more: Any) -> dict[str, Any]:
    return {
        "kind": "image",
        "label": "Figure 1",
        "section": TITLE,
        "anchor": TITLE,
        # Numbers only the image's labels print.
        "text": "Rent burden was 41 percent in the North and 37 percent in the South.",
        **more,
    }


def _map(fact: dict[str, Any]) -> ReasoningMap:
    m = a_map()
    m["facts"].append(
        {"id": "F3", "derived": {"method": "tabulation", "data": ["D1"]}, **fact}
    )
    m["claims"][0]["rests_on"].append("F3")
    return ReasoningMap.model_validate(m)


def _check(fact: dict[str, Any], report: str) -> list[str]:
    return check_map(_map(fact), report)


def test_labelled_values_of_a_figure_the_text_refers_to_stand() -> None:
    assert _check(_fact(), REPORT + _figure()) == []


def test_as_a_figure_fact_the_same_values_point_to_an_image_fact() -> None:
    problems = _check(_fact(kind="figure"), REPORT + _figure())

    assert problems
    assert all('an "image" fact' in p for p in problems)


def test_a_figure_with_no_image_has_nothing_to_read_from() -> None:
    (problem,) = _check(_fact(), REPORT + _figure(image=False))

    assert "no image is printed with Figure 1" in problem


def test_a_figure_the_text_never_refers_to_is_refused() -> None:
    (problem,) = _check(_fact(), REPORT + _figure(referred=False))

    assert "never refers to Figure 1" in problem


def test_another_figures_number_is_no_reference() -> None:
    report = REPORT + _figure(referred=False) + "\nFigure 12 shows the trend.\n"

    (problem,) = _check(_fact(), report)

    assert "never refers to Figure 1" in problem


def test_only_a_numbered_figure_is_read_from_its_image() -> None:
    unnumbered = "Rent Burden in 45 Cities"
    report = REPORT + _figure().replace(TITLE, unnumbered)

    (problem,) = _check(
        _fact(label=None, section=unnumbered, anchor=unnumbered), report
    )

    assert "has to number the figure" in problem


def test_the_readable_map_says_the_values_come_from_the_figures_labels() -> None:
    rendered = render_map(_map(_fact()))

    assert "(Read from Figure 1's labels.)" in rendered
    assert "(Summary of Figure 1.)" not in rendered


def test_a_placeholder_where_an_image_was_is_no_image() -> None:
    report = REPORT + _figure().replace(IMAGE, "<!-- image -->")

    (problem,) = _check(_fact(), report)

    assert "no image is printed with Figure 1" in problem


def test_only_the_body_refers_to_a_figure() -> None:
    # The image's alt text and a list of figures name it; the body doesn't.
    report = (
        "List of figures\n\nFigure 1. Rent Burden in 45 Cities\n\n"
        + REPORT
        + _figure(referred=False).replace(IMAGE, IMAGE.replace("![]", "![Figure 1]"))
    )

    problems = _check(_fact(), report)

    assert any("never refers to Figure 1" in p for p in problems)


@pytest.mark.parametrize(
    "mention",
    [
        "As Fig. 1 shows, the North is burdened.",
        "The regions differ (see Fig. 1).",
        "Figures 1 and 2 compare the regions.",
        "Figs. 1–3 compare the regions.",
        "Figures 1-3 compare the regions.",
        "Figures 3, 1 and 4 compare the regions.",
    ],
)
def test_a_short_or_plural_reference_counts(mention: str) -> None:
    report = REPORT + _figure(referred=False).replace("The regions differ.", mention)

    assert _check(_fact(), report) == []


def test_another_figures_number_in_a_list_is_no_reference() -> None:
    report = REPORT + _figure(referred=False).replace(
        "The regions differ.", "Figures 2 and 12 compare the regions."
    )

    (problem,) = _check(_fact(), report)

    assert "never refers to Figure 1" in problem


def test_a_huge_range_costs_no_more_than_a_small_one() -> None:
    report = REPORT + _figure(referred=False).replace(
        "The regions differ.", "Figures 1 to 999999999999 compare the regions."
    )

    # Named as the range's first end; the range itself is never spelled out.
    assert _check(_fact(), report) == []
    huge = report.replace("Figures 1 to", "Figures 2 to")
    (problem,) = _check(_fact(), huge)
    assert "never refers to Figure 1" in problem


@pytest.mark.parametrize("number", ["2-1", "A-1", "2.1", "S1"])
def test_a_figure_numbered_by_chapter_or_appendix_is_referred_to_by_that_number(
    number: str,
) -> None:
    title = TITLE.replace("Figure 1", f"Figure {number}")
    report = REPORT + _figure().replace(TITLE, title).replace(
        "Figure 1 compares", f"As Figure {number} shows, it compares"
    )
    fact = _fact(label=f"Figure {number}", section=title, anchor=title)

    assert _check(fact, report) == []


def test_another_chapters_figure_is_no_reference() -> None:
    title = TITLE.replace("Figure 1", "Figure 2-1")
    report = REPORT + _figure().replace(TITLE, title).replace(
        "Figure 1 compares", "Figure 2-2 compares"
    )
    fact = _fact(label="Figure 2-1", section=title, anchor=title)

    (problem,) = _check(fact, report)

    assert "never refers to Figure 2-1" in problem


def test_the_next_figures_image_is_not_this_figures() -> None:
    # Figure 1 has no image; Figure 2's follows its own caption, within reach of Figure 1's.
    report = REPORT + _figure(image=False).replace(
        "SOURCE: The 2024 survey.",
        "Figure 2. Rent Burden by Region\n\n" + IMAGE,
    )

    (problem,) = _check(_fact(), report)

    assert "no image is printed with Figure 1" in problem


def test_another_figures_caption_is_no_reference() -> None:
    report = (
        REPORT
        + _figure(referred=False)
        + ("\nFigure 2. Rent Burden Compared with Figure 1\n\n" + IMAGE + "\n")
    )

    (problem,) = _check(_fact(), report)

    assert "never refers to Figure 1" in problem
