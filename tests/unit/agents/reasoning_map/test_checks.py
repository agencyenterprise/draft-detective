"""What code catches in a reasoning map before anyone reads it."""

from lib.agents.reasoning_map.anchors import locate
from lib.agents.reasoning_map.checks import check_map, parse_map, summary
from lib.agents.reasoning_map.schema import ReasoningMap
from tests.unit.agents.reasoning_map.map_fixture import REPORT, a_map, as_json


def _problems(**changes: object) -> list[str]:
    reasoning_map, problems = parse_map(as_json(a_map(**changes)))
    assert reasoning_map is not None, problems
    return check_map(reasoning_map, REPORT)


def test_a_sound_map_has_no_problems_and_gets_its_lines() -> None:
    reasoning_map = ReasoningMap.model_validate(a_map())

    assert check_map(reasoning_map, REPORT) == []
    # The fact a PDF hyphenated across two lines still pins, to both lines.
    rents = reasoning_map.facts[0]
    assert rents.lines is not None and (rents.lines.start, rents.lines.end) == (10, 11)
    assert reasoning_map.recommendations[0].lines is not None


def test_invalid_json_and_misspelled_fields_are_reported() -> None:
    assert parse_map("{not json")[1][0].startswith("The file is not valid JSON")

    broken = a_map()
    broken["claims"][0]["restson"] = broken["claims"][0].pop("rests_on")
    _, problems = parse_map(as_json(broken))
    assert any("claims.0.restson" in p for p in problems)
    assert any("claims.0.rests_on" in p for p in problems)


def test_links_must_reach_the_layer_below() -> None:
    m = a_map()
    m["claims"][0]["rests_on"] = ["F1", "F9"]
    m["recommendations"][0]["rests_on"] = ["F1"]
    problems = _problems(claims=m["claims"], recommendations=m["recommendations"])

    assert "C1: rests on F9, which isn't a fact of the map." in problems
    assert "R1: rests on F1, which isn't a claim of the map." in problems


def test_facts_and_data_nothing_rests_on_are_reported() -> None:
    m = a_map()
    m["claims"][0]["rests_on"] = ["F1"]
    problems = _problems(claims=m["claims"])

    assert problems == ["F2: nothing rests on it. Link it, or leave it out of the map."]


def test_ids_must_be_unique_and_of_their_layer() -> None:
    m = a_map()
    m["facts"][1]["id"] = "C1"
    problems = _problems(facts=m["facts"])

    assert any(p.startswith("C1: an id here is F") for p in problems)
    assert "C1: used for more than one item." in problems


def test_a_fact_is_derived_or_cited_and_a_stated_reason_says_where() -> None:
    m = a_map()
    m["facts"][0]["cited"] = "Smith 2020"
    m["claims"][0]["because"].pop("where")
    problems = _problems(facts=m["facts"], claims=m["claims"])

    assert any(p.startswith("F1: say where it comes from") for p in problems)
    assert any(p.startswith("C1: a stated") for p in problems)


def test_an_anchor_must_be_the_reports_words() -> None:
    m = a_map()
    m["claims"][0]["anchor"] = "Housing is unaffordable for most renters."
    problems = _problems(claims=m["claims"])

    assert len(problems) == 1 and problems[0].startswith(
        "C1: its anchor isn't in the report"
    )


def test_the_text_must_quote_its_anchor_outside_brackets() -> None:
    m = a_map()
    m["facts"][0]["text"] = "Rents grew much faster than wages [in every region]."
    problems = _problems(facts=m["facts"])

    assert len(problems) == 1 and problems[0].startswith(
        "F1: its text says 'Rents grew much faster than wages'"
    )


def test_typography_doesnt_stop_an_anchor_matching() -> None:
    report = "The panel’s *final* estimate — 12 percent — held.\n"

    assert locate("The panel's final estimate - 12 percent - held", report) == (1, 1)


def test_a_missing_report_is_reported() -> None:
    reasoning_map = ReasoningMap.model_validate(a_map())

    assert check_map(reasoning_map, None) == [
        "The report '/attachments/report.md' isn't among the files."
    ]


def test_the_summary_caps_what_the_mapper_reads() -> None:
    text = summary([f"F{n}: wrong." for n in range(50)], lambda: "sound")

    assert text.startswith("The map has 50 problem(s)")
    assert "…and 10 more" in text
    assert summary([], lambda: "sound") == "sound"
