"""Facts that report a table or a figure, and the converter marks matching ignores."""

from typing import Any

from lib.agents.reasoning_map.anchors import comparable, locate
from lib.agents.reasoning_map.checks import check_map
from lib.agents.reasoning_map.render import render_map
from lib.agents.reasoning_map.schema import Fact, ReasoningMap
from tests.unit.agents.reasoning_map.map_fixture import REPORT, a_map

TABLE = """
Table 2 shows how many renters were burdened, by region.

Table 2. Rent Burden by Region

| Region | Share | Renters |
| --- | --- | --- |
| North | 41% | 1666 |
| South | 0.40 | 316 |

NOTE: Shares are of all renters surveyed.

Rents kept rising after 2019.
"""

FIGURE = """
Figure 1 compares the regions.

Figure 1. Rent Burden in 45 Cities

SOURCE: The 2024 survey.

The South stands out in the figure.

Rents rose by 12 percent in 2025.
"""


def _check(fact: dict[str, Any], report: str) -> list[str]:
    m = a_map()
    m["facts"].append(
        {"id": "F3", "derived": {"method": "tabulation", "data": ["D1"]}, **fact}
    )
    m["claims"][0]["rests_on"].append("F3")
    return check_map(ReasoningMap.model_validate(m), report)


def _table_fact(text: str, **more: Any) -> dict[str, Any]:
    return {
        "kind": "table",
        "label": "Table 2",
        "section": "Table 2. Rent Burden by Region",
        "anchor": "Table 2. Rent Burden by Region",
        "text": text,
        **more,
    }


def _figure_fact(text: str) -> dict[str, Any]:
    return {
        "kind": "figure",
        "label": "Figure 1",
        "section": "Figure 1. Rent Burden in 45 Cities",
        "anchor": "Figure 1. Rent Burden in 45 Cities",
        "text": text,
    }


def test_a_table_fact_whose_numbers_the_table_prints_is_sound() -> None:
    # Values compare however they are printed: "1,666" and "1666", "0.4" and "0.40".
    fact = _table_fact(
        "In the North, 41 percent of 1,666 renters were burdened; in the South, 0.4."
    )

    assert _check(fact, REPORT + TABLE) == []


def test_a_number_the_table_doesnt_print_is_named() -> None:
    problems = _check(
        _table_fact("In the North, 43 percent of renters were burdened."),
        REPORT + TABLE,
    )

    assert problems == [
        "F3: its text gives 43, which Table 2 doesn't print. Report the table's figures as printed; "
        "a number the report prints elsewhere goes in [brackets]."
    ]


def test_a_table_is_read_from_the_paragraph_before_it_to_its_notes() -> None:
    # "2019" is in the paragraph after the table's notes: not the table's.
    problems = _check(
        _table_fact("Since 2019, 41 percent of renters were burdened."), REPORT + TABLE
    )

    assert [p.split(",")[0] for p in problems] == ["F3: its text gives 2019"]


def test_a_flattened_table_runs_to_the_next_heading() -> None:
    report = (
        REPORT
        + "\nTable 2. Rent Burden by Region\n\nNorth 41\nSouth 37\n\n# Annex\n\nWest 12\n"
    )

    assert _check(_table_fact("North 41, South 37."), report) == []
    assert _check(_table_fact("West 12."), report)


def test_a_bracketed_number_need_only_be_in_the_report() -> None:
    # "2,000" is the survey's size, stated in Methods.
    assert (
        _check(
            _table_fact("[Of 2,000 renters surveyed,] 41 percent in the North."),
            REPORT + TABLE,
        )
        == []
    )
    assert _check(
        _table_fact("[Of 3,000 renters surveyed,] 41 percent in the North."),
        REPORT + TABLE,
    )


def test_a_figure_fact_can_only_report_what_is_printed_around_it() -> None:
    report = REPORT + FIGURE

    assert (
        _check(_figure_fact("Figure 1 compares rent burden in 45 cities."), report)
        == []
    )
    problems = _check(_figure_fact("The South's burden reached 27 percent."), report)
    assert len(problems) == 1 and "quote the sentence in the body" in problems[0]
    # The second paragraph after the caption is no longer the figure's.
    assert _check(_figure_fact("Rents rose by 12 percent."), report)


def test_an_image_placeholder_doesnt_end_a_figures_text() -> None:
    # As docling converts a figure: its caption, the image, its source, then the text.
    report = REPORT + (
        "\nFigure 1. Rent Burden in 45 Cities\n\n<!-- image -->\n\n"
        "Source: The 2024 survey of 2,000 renters.\n\n"
        "Rents rose by 12 percent in 2025.\n\n![chart](img.png)\n\nMore text with 99.\n"
    )

    assert (
        _check(
            _figure_fact("In 2025, rents rose by 12 percent among 2,000 renters."),
            report,
        )
        == []
    )
    assert _check(_figure_fact("99 cities."), report)


def test_a_table_or_figure_fact_names_its_label_and_a_quote_doesnt() -> None:
    unlabelled = _check(
        _table_fact("41 percent in the North.", label=None), REPORT + TABLE
    )
    assert unlabelled == [
        'F3: a table fact names its table in "label", as the report numbers it ("Table 2").'
    ]
    wrong = _check(
        _table_fact("41 percent in the North.", label="Table 3"), REPORT + TABLE
    )
    assert wrong == [
        'F3: its anchor is the title of Table 3, as printed, starting with "Table 3".'
    ]
    quoted = {
        "section": "Findings",
        "label": "Table 2",
        "text": "Rents rose faster than wages in every region [the authors] studied.",
        "anchor": "Rents rose faster than wages in every region we studied.",
    }
    assert _check(quoted, REPORT) == [
        'F3: "label" names the table or figure of a table or figure fact; a quoted fact leaves it out.'
    ]


def test_a_map_written_with_from_table_reads_as_a_table_or_figure_fact() -> None:
    table = Fact.model_validate(
        {
            "id": "F3",
            "section": "x",
            "text": "t",
            "anchor": "Table A.1. Inter-Rater Reliability",
            "from_table": True,
        }
    )
    figure = Fact.model_validate(
        {
            "id": "F4",
            "section": "x",
            "text": "t",
            "anchor": "**Figure 2.** Trends",
            "from_table": True,
        }
    )
    quote = Fact.model_validate(
        {"id": "F5", "section": "x", "text": "t", "anchor": "t", "from_table": False}
    )

    assert (table.kind, table.label) == ("table", "Table A.1")
    assert (figure.kind, figure.label) == ("figure", "Figure 2")
    assert (quote.kind, quote.label) == ("quote", None)


def test_the_readable_map_marks_a_summary_and_leaves_lines_out() -> None:
    m = a_map()
    m["facts"].append(
        {
            "id": "F3",
            "derived": {"method": "tabulation", "data": ["D1"]},
            **_table_fact("41 percent in the North."),
        }
    )
    m["claims"][0]["rests_on"].append("F3")
    reasoning_map = ReasoningMap.model_validate(m)
    assert check_map(reasoning_map, REPORT + TABLE) == []

    markdown = render_map(reasoning_map)
    assert (
        "- **F3 (Table 2. Rent Burden by Region).** 41 percent in the North. (Summary of Table 2.)"
        in markdown
    )
    assert reasoning_map.facts[2].lines is not None and "line" not in markdown


def test_footnote_markers_and_table_marks_dont_count() -> None:
    report = (
        "IRT models solvers and items.[[3]](#footnote-4) Rather than treating items alike, it weighs them.\n"
        "Rents rose¹² in every region[^4] we studied.\n\n"
        "| Region | Share |\n| --- | :---: |\n| Posterior | 0.39 |\n"
        "<table><tr><td>Given</td><td>0.51</td></tr></table>\n"
    )

    assert locate(
        "IRT models solvers and items. Rather than treating items alike, it weighs them.",
        report,
    )
    assert locate("Rents rose in every region we studied.", report)
    assert locate("Posterior 0.39", report)
    assert locate("Given 0.51", report)
    # A copy that keeps the markers matches too.
    assert locate("solvers and items.[[3]](#footnote-4) Rather than", report)


def test_an_exponent_is_not_a_footnote() -> None:
    assert comparable("10²") != comparable("10")
    assert comparable("rent¹²") == comparable("rent")


def test_a_footnote_marker_copied_into_the_text_is_not_an_edit() -> None:
    report = "* **Measure and report difficulty.[[1]](#footnote-2)** Reporting helps.\n"
    m = a_map()
    m["recommendations"][0].update(
        section="Measure",
        text="Measure and report difficulty.[[1]](#footnote-2) Reporting helps.",
        anchor="Measure and report difficulty.[[1]](#footnote-2)** Reporting helps.",
    )
    problems = check_map(ReasoningMap.model_validate(m), REPORT + report)

    assert not [p for p in problems if p.startswith("R1")]


def test_a_number_keeps_its_sign() -> None:
    report = (
        REPORT
        + "\nTable 2. Rent Burden by Region\n\n| Region | Change |\n| --- | --- |\n| North | -0.40 |\n| South | −0.26 |\n"
    )

    assert (
        _check(
            _table_fact("Rents changed by -0.4 in the North and −0.26 in the South."),
            report,
        )
        == []
    )
    assert _check(_table_fact("Rents changed by 0.40 in the North."), report)


def test_a_spelled_out_number_is_checked_like_digits() -> None:
    # Two corridors are counted from the rows, not printed: the motivating "nine of 27".
    problems = _check(
        _table_fact("Two of the 1,666 renters were in the North."), REPORT + TABLE
    )
    assert [p.split(",")[0] for p in problems] == ["F3: its text gives Two"]
    # "one" alone reads as a word; a printed value written out passes.
    assert (
        _check(
            _table_fact("One region had forty-one percent burdened."), REPORT + TABLE
        )
        == []
    )


def test_a_wrapped_note_is_read_to_its_end() -> None:
    table = REPORT + (
        "\nTable 2. Rent Burden by Region\n\n| Region | Share |\n| --- | --- |\n| North | 41% |\n\n"
        "NOTE: Survey coverage was\n43 cities.\n\nOther text with 77.\n"
    )
    figure = REPORT + (
        "\nFigure 1. Rent Burden in 45 Cities\n\nSOURCE: The survey of\n2,000 renters.\n\n"
        "Rents rose by 12 percent.\n\nOther text with 77.\n"
    )

    assert _check(_table_fact("North 41, across 43 cities."), table) == []
    assert _check(_table_fact("77 cities."), table)
    assert (
        _check(_figure_fact("Of 2,000 renters, rents rose by 12 percent."), figure)
        == []
    )
    assert _check(_figure_fact("77 cities."), figure)


def test_inline_tags_and_long_exponents() -> None:
    assert comparable("Rents <strong>rose</strong>, but wages fell.") == comparable(
        "Rents rose, but wages fell."
    )
    assert comparable("rent<sup>12</sup>, but") == comparable("rent, but")
    assert comparable("10¹²") != comparable("10¹")
    assert comparable("10<sup>2</sup>") != comparable("102")


def test_a_table_the_report_doesnt_number_needs_no_label() -> None:
    report = (
        REPORT
        + "\nMedian rent by region, 2024\n\n| Region | Rent |\n| --- | --- |\n| North | 1,250 |\n"
    )
    fact = {
        "kind": "table",
        "section": "Median rent by region, 2024",
        "anchor": "Median rent by region, 2024",
        "text": "Median rent in the North was 1,250 in 2024.",
    }

    assert _check(fact, report) == []
    assert _check({**fact, "text": "Median rent in the North was 1,300."}, report)


def test_a_title_over_two_lines_is_read_whole() -> None:
    # As a converter splits a title: its number, then the title as a heading.
    report = (
        REPORT
        + "\nTABLE 3.1\n\n## Survey Results\n\n| Group | Share |\n| --- | --- |\n| A | 41% |\n"
    )
    fact = {
        "kind": "table",
        "label": "Table 3.1",
        "section": "Survey Results",
        "anchor": "TABLE 3.1 Survey Results",
        "text": "Group A answered 41 percent.",
    }

    assert _check(fact, report) == []


def test_an_exponent_is_part_of_the_value() -> None:
    report = (
        REPORT
        + "\nTable 2. Rates\n\n| Rate | Value |\n| --- | --- |\n| A | 1e-5 |\n| B | 10² |\n"
    )

    assert (
        _check(
            _table_fact(
                "A was 1e-5 and B 10².",
                anchor="Table 2. Rates",
                section="Table 2. Rates",
            ),
            report,
        )
        == []
    )
    assert (
        _check(
            _table_fact(
                "B was 100.", anchor="Table 2. Rates", section="Table 2. Rates"
            ),
            report,
        )
        == []
    )
    assert _check(
        _table_fact("A was 5.", anchor="Table 2. Rates", section="Table 2. Rates"),
        report,
    )
    assert _check(
        _table_fact("B was 10.", anchor="Table 2. Rates", section="Table 2. Rates"),
        report,
    )


def test_a_table_doesnt_borrow_the_one_before_it() -> None:
    report = REPORT + (
        "\nTable 1. Masks\n\n| Mask | Factor |\n| --- | --- |\n| Respirator | 200 |\n"
        "\nNOTE: Factors from 2019 tests.\n\n"
        "Table 2. Gowns\n\n| Gown | Factor |\n| --- | --- |\n| Coverall | 50 |\n"
    )
    fact = _table_fact(
        "Coverall factor 50.",
        label="Table 2",
        anchor="Table 2. Gowns",
        section="Table 2. Gowns",
    )

    assert _check(fact, report) == []
    assert _check({**fact, "text": "Respirator factor 200."}, report)
    assert _check({**fact, "text": "Tested in 2019."}, report)


def test_a_footnote_prints_no_value_and_a_signed_exponent_stays() -> None:
    report = (
        REPORT
        + "\nTable 2. Rents\n\n| Region | Share |\n| --- | --- |\n| North | 41%[[7]](#footnote-6) |\n"
    )
    fact = _table_fact(
        "North 41 percent.", anchor="Table 2. Rents", section="Table 2. Rents"
    )

    assert _check(fact, report) == []
    assert _check({**fact, "text": "North 7 percent."}, report)
    assert _check({**fact, "text": "North 6 percent."}, report)
    assert comparable("10⁻³") != comparable("10⁻⁵")


def test_a_footnote_link_in_the_text_is_no_bracketed_scope() -> None:
    report = (
        REPORT
        + "\nTable 2. Rents\n\n| Region | Share |\n| --- | --- |\n| North | 41%[[7]](#footnote-6) |\n"
    )
    fact = _table_fact(
        "North 41%[[7]](#footnote-6).",
        anchor="Table 2. Rents",
        section="Table 2. Rents",
    )

    assert _check(fact, report) == []


def test_an_unpunctuated_caption_ends_the_table_before_it() -> None:
    report = (
        REPORT
        + "\nTABLE 1.1 Results\n\nNorth 41\n\nTABLE 1.2 Other Results\n\nSouth 99\n"
    )
    fact = _table_fact(
        "North 41.",
        label="Table 1.1",
        anchor="TABLE 1.1 Results",
        section="TABLE 1.1 Results",
    )
    prose = (
        REPORT
        + "\nTable 2. Rents\n\nNorth 41\n\nTable 2 shows that rents rose by 12 percent.\n"
    )

    assert _check(fact, report) == []
    assert _check({**fact, "text": "North 99."}, report)
    # Prose citing a table, lowercase after its number, doesn't end the table.
    assert (
        _check(
            _table_fact(
                "Rents rose by 12 percent.",
                anchor="Table 2. Rents",
                section="Table 2. Rents",
            ),
            prose,
        )
        == []
    )


def test_a_power_without_a_value_reads_as_its_base() -> None:
    report = (
        REPORT
        + "\nTable 2. Storage\n\n| Room | Temperature |\n| --- | --- |\n| Cold | 0⁰C |\n| Big | 9⁹⁹⁹⁹⁹⁹⁹ |\n"
    )
    fact = _table_fact(
        "The cold room was kept at 0⁰C.",
        anchor="Table 2. Storage",
        section="Table 2. Storage",
    )

    assert _check(fact, report) == []
    assert _check({**fact, "text": "The cold room was kept at 5 degrees."}, report)
