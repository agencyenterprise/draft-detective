"""The readable map rendered from the JSON, and ids put in the report's order."""

from lib.agents.reasoning_map.checks import check_map
from lib.agents.reasoning_map.order import in_report_order
from lib.agents.reasoning_map.render import render_map
from lib.agents.reasoning_map.schema import ReasoningMap
from tests.unit.agents.reasoning_map.map_fixture import REPORT, a_map


def _placed(**changes: object) -> ReasoningMap:
    reasoning_map = ReasoningMap.model_validate(a_map(**changes))
    assert check_map(reasoning_map, REPORT) == []
    return reasoning_map


def test_the_readable_map_keeps_the_skills_format_with_lines_and_supports() -> None:
    markdown = render_map(_placed())

    assert markdown.startswith("# Reasoning map\n\nHow the report reasons")
    assert "## Audience\n\nState housing officials." in markdown
    assert (
        "- **D1.** The 2024 national renter panel survey. Supports F1, F2." in markdown
    )
    assert (
        "- **F1 (Findings; lines 10–11).** Rents rose faster than wages in every region "
        "[the authors] studied. Derived: comparison of rent and wage growth over D1. Supports C1."
    ) in markdown
    assert (
        "- **C1 (Conclusions; line 15).** Housing has become unaffordable for most renters. "
        "Rests on F1, F2. Because: a household is cost-burdened above 30 percent "
        "(stated, Methods). Supports R1."
    ) in markdown
    assert markdown.rstrip().endswith(
        "Because: assistance lowers the rent burden (inferred)."
    )


def test_an_empty_layer_leaves_out_its_section() -> None:
    reasoning_map = _placed()
    reasoning_map.recommendations = []

    assert "## Recommendations" not in render_map(reasoning_map)


def test_ids_follow_the_report_and_links_follow_the_ids() -> None:
    ordered = in_report_order(_placed())

    # F2 (the survey sentence) comes first in the report, so it becomes F1.
    assert [f.text[:12] for f in ordered.facts] == ["In the 2024 ", "Rents rose f"]
    assert [f.id for f in ordered.facts] == ["F1", "F2"]
    assert ordered.claims[0].rests_on == ["F2", "F1"]
    assert all(f.derived and f.derived.data == ["D1"] for f in ordered.facts)


def test_a_data_source_without_an_anchor_sits_where_its_first_fact_does() -> None:
    m = a_map()
    m["data"].append({"id": "D2", "text": "Regional wage series."})
    m["data"].reverse()  # D2 first in the file
    m["facts"][0]["derived"]["data"] = ["D2"]  # the rents fact, later in the report
    ordered = in_report_order(_placed(data=m["data"], facts=m["facts"]))

    assert [d.text for d in ordered.data] == [
        "The 2024 national renter panel survey.",
        "Regional wage series.",
    ]
    assert ordered.facts[1].derived is not None and ordered.facts[1].derived.data == [
        "D2"
    ]
