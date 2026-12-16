"""What code catches in a reasoning map before anyone reads it."""

from lib.agents.reasoning_map.anchors import (
    Located,
    locate,
    normalize,
    unquoted_fragments,
)
from lib.agents.reasoning_map.checks import check_map, parse_map, summary
from lib.agents.reasoning_map.schema import ReasoningMap
from tests.unit.agents.reasoning_map.map_fixture import REPORT, a_map, as_json


def _lines(found: Located | None) -> tuple[int, int] | None:
    return (found.start, found.end) if found else None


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
    broken["claims"][0]["becuase"] = broken["claims"][0].pop("because")
    _, problems = parse_map(as_json(broken))
    assert any("claims.0.becuase" in p for p in problems)
    assert any("claims.0.because" in p for p in problems)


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

    assert _lines(locate("The panel's final estimate - 12 percent - held", report)) == (
        1,
        1,
    )


def test_unicode_forms_of_one_character_dont_stop_an_anchor_matching() -> None:
    # A ligature and a soft hyphen from a PDF, a non-breaking space, a non-breaking
    # hyphen, a minus sign and an ellipsis character from Word.
    report = (
        "The ﬁnancial burden of long\u2011term care fell by \u22122 percent "
        "in 2020\u00a0\u2026 though devel\u00adop\u00ad\nment slowed.\n"
    )

    assert _lines(
        locate(
            "The financial burden of long-term care fell by -2 percent in 2020 ... "
            "though development slowed.",
            report,
        )
    ) == (1, 2)
    assert locate("fell by 2 percent", report) is None


def test_a_soft_hyphen_breaks_a_capitalized_word_too() -> None:
    report = "## DEVEL\u00ad\nOPMENT GOALS\n"

    assert _lines(locate("Development goals", report)) == (1, 2)


def test_superscripts_fractions_and_symbols_stay_as_written() -> None:
    report = "The dose was 10⁶ units for 1½ percent of Microsoft Excel™ users.\n"

    assert locate("The dose was 106 units", report) is None
    assert locate("2 percent", report) is None
    assert _lines(locate("of Microsoft Excel", report)) == (1, 1)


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


def test_a_table_fact_reports_figures_under_the_tables_title() -> None:
    report = (
        REPORT
        + "\nTable 2. Rent Burden by Region\n\n| Region | Share |\n| North | 41% |\n"
    )
    m = a_map()
    m["facts"].append(
        {
            "id": "F3",
            "section": "Table 2. Rent Burden by Region",
            "text": "In the North, 41 percent of renters were rent-burdened.",
            "anchor": "Table 2. Rent Burden by Region",
            "kind": "table",
            "label": "Table 2",
            "derived": {"method": "survey tabulation", "data": ["D1"]},
        }
    )
    m["claims"][0]["rests_on"].append("F3")
    reasoning_map = ReasoningMap.model_validate(m)

    assert check_map(reasoning_map, report) == []
    # As a quote, the same fact fails: its text doesn't quote the title.
    m["facts"][2].update(kind="quote", label=None)
    assert check_map(ReasoningMap.model_validate(m), report)


def test_a_repeated_sentence_pins_under_the_section_the_item_names() -> None:
    report = (
        "# Summary\n\nHousing has become unaffordable for most renters.\n\n"
        # A caption that mentions "summary" is not the Summary heading.
        "Table 4. Summary of conclusions\n\n"
        "# Conclusions\n\nHousing has become unaffordable for most renters.\n"
    )
    anchor = "Housing has become unaffordable for most renters."

    assert _lines(locate(anchor, report, section="Conclusions")) == (9, 9)
    assert _lines(locate(anchor, report, section="Summary")) == (3, 3)
    assert _lines(locate(anchor, report)) == (3, 3)


def test_a_compound_hyphenated_at_a_line_end_still_matches() -> None:
    report = "We expect long-\nterm effects on the develop-\nment of rents.\n"

    assert _lines(
        locate("We expect long-term effects on the development of rents.", report)
    ) == (1, 3)


def test_lowercasing_that_adds_characters_keeps_offsets() -> None:
    report = "İstanbul rents rose.\nRents in Ankara fell.\n"
    norm = normalize(report)

    assert len(norm.text) == len(norm.origin)
    assert _lines(locate("Rents in Ankara fell.", report, norm)) == (2, 2)


def test_words_added_or_reordered_outside_brackets_are_caught() -> None:
    anchor = "Rents rose faster than wages in every region we studied."

    assert unquoted_fragments(
        "Rents rose not faster than wages in every region we studied.", anchor
    )
    assert unquoted_fragments(
        "In every region we studied … rents rose faster than wages.", anchor
    )
    assert (
        unquoted_fragments(
            "[The authors found that] rents rose faster than wages … in every region we studied.",
            anchor,
        )
        == []
    )


def test_an_empty_citation_is_no_source() -> None:
    m = a_map()
    m["facts"][0].pop("derived")
    m["facts"][0]["cited"] = "  "

    assert any(
        p.startswith("F1: say where it comes from") for p in _problems(facts=m["facts"])
    )


def test_lines_the_model_wrote_are_replaced_by_what_code_finds() -> None:
    m = a_map()
    m["data"][0]["lines"] = {"start": 1, "end": 2}
    m["facts"][0]["lines"] = {"start": 99, "end": 99}
    reasoning_map = ReasoningMap.model_validate(m)
    check_map(reasoning_map, REPORT)

    assert reasoning_map.data[0].lines is None
    assert (
        reasoning_map.facts[0].lines is not None
        and reasoning_map.facts[0].lines.start == 10
    )


def test_malformed_ids_are_reported_not_raised() -> None:
    m = a_map()
    m["facts"][1]["id"] = ""
    m["data"].append({"id": "D²", "text": "A stray source."})
    problems = _problems(facts=m["facts"], data=m["data"])

    assert any(p.startswith(": an id here is F") for p in problems)
    assert any(p.startswith("D²: an id here is D") for p in problems)


def test_the_report_must_be_an_attachment() -> None:
    problems = _problems(report="/live-report/intake.md")

    assert problems == [
        "report: '/live-report/intake.md' isn't an attached report. Give the path under /attachments/ you were given."
    ]


def test_a_conclusion_without_evidence_rests_on_nothing() -> None:
    m = a_map()
    m["claims"].append(
        {
            "id": "C2",
            "section": "Conclusions",
            "text": "Housing has become unaffordable for most renters.",
            "anchor": "Housing has become unaffordable for most renters.",
            "rests_on": [],
            "because": {
                "reason": "the report gives no evidence for it",
                "basis": "not explicit",
            },
        }
    )

    assert _problems(claims=m["claims"]) == []


def test_a_table_title_pins_to_its_caption_not_the_list_of_tables() -> None:
    report = (
        "List of Tables\n\nTable 2. Rent Burden by Region\n\n# Findings\n\n"
        "Table 2. Rent Burden by Region\n\n| North | 41% |\n"
    )
    title = "Table 2. Rent Burden by Region"

    assert _lines(locate(title, report, section=title)) == (7, 7)


def test_a_caption_wins_over_the_same_words_elsewhere() -> None:
    report = (
        "Rent Burden by Region varies widely.\n\n## Rent Burden by Region\n\n"
        "Table 3. Rent Burden by Region\n\n| North | 41% |\n"
    )

    assert _lines(
        locate(
            "Rent Burden by Region", report, section="Table 3. Rent Burden by Region"
        )
    ) == (5, 5)


def test_minus_signs_and_ranges_still_count() -> None:
    report = "Growth was -2 percent among 10–20 participants.\n"

    assert locate("Growth was 2 percent", report) is None
    assert _lines(
        locate("Growth was -2 percent among 10-20 participants.", report)
    ) == (1, 1)
    assert unquoted_fragments("Growth was 2 percent.", "Growth was -2 percent.")


def test_a_table_section_written_with_a_comma_matches_its_caption() -> None:
    report = (
        "List of Tables\n\nTable 3. Rent Burden by Region\n\n"
        "Rent Burden by Region varies widely.\n\nTable 3. Rent Burden by Region\n"
    )

    assert _lines(
        locate(
            "Rent Burden by Region", report, section="Table 3, Rent Burden by Region"
        )
    ) == (7, 7)


def test_a_bold_lead_in_paragraph_is_not_its_own_heading() -> None:
    report = (
        "# Summary\n\n**Housing costs.** Rents rose 20 percent in two years.\n\n"
        "# Housing costs\n\nRents rose 20 percent in two years.\n"
    )

    assert _lines(
        locate("Rents rose 20 percent in two years.", report, section="Housing costs")
    ) == (7, 7)


def test_an_anchor_matches_whole_numbers_and_words_only() -> None:
    report = "12 percent of respondents agreed.\n"

    assert locate("2 percent of respondents agreed.", report) is None
    assert _lines(locate("12 percent of respondents agreed.", report)) == (1, 1)


def test_a_range_wrapped_at_a_line_end_still_matches() -> None:
    report = "Rents rose in the 2019–\n2020 period by 10 –\n20 percent.\n"

    assert _lines(locate("in the 2019-2020 period by 10-20 percent", report)) == (1, 3)


def test_a_summary_line_that_opens_with_the_section_words_is_not_the_heading() -> None:
    report = (
        "# Summary\n\n- Rent burden rose in every region.\n\n"
        "## Rent burden\n\nAcross the panel, Rent burden rose in every region.\n"
    )

    assert _lines(
        locate("Rent burden rose in every region.", report, section="Rent burden")
    ) == (7, 7)


def test_with_run_in_heads_the_line_that_opens_with_the_section_wins() -> None:
    report = (
        "Rents rose 20 percent in two years.\n\n"
        "**Housing costs.** Rents rose 20 percent in two years.\n"
    )

    assert _lines(
        locate("Rents rose 20 percent in two years.", report, section="Housing costs")
    ) == (3, 3)


def test_a_caption_after_a_page_break_inside_a_hyphenated_word_still_matches() -> None:
    # From a real PDF: "pan-" ends a page and the next table's caption follows it.
    report = "indicating that pan-\nTable 3. Needs Identified\n\nTier 1 needs\n"

    assert _lines(locate("Table 3. Needs Identified", report)) == (2, 2)


def test_an_unspaced_dash_between_words_separates_them() -> None:
    report = "Rents rose 20 percent—the most since 1990.\n"

    assert _lines(locate("Rents rose 20 percent", report)) == (1, 1)
    assert _lines(locate("the most since 1990.", report)) == (1, 1)


def test_a_compound_wrapped_before_a_capital_still_matches() -> None:
    report = "Rents returned to pre-\nCOVID levels in Sub-\nSaharan Africa.\n"

    assert _lines(
        locate("Rents returned to pre-COVID levels in Sub-Saharan Africa.", report)
    ) == (1, 3)


def test_a_run_in_head_beats_a_later_repeat() -> None:
    report = (
        "**Housing costs.** Rents rose 20 percent in two years.\n\n"
        "# Conclusions\n\nAs shown, rents rose 20 percent in two years.\n"
    )

    assert _lines(
        locate("Rents rose 20 percent in two years.", report, section="Housing costs")
    ) == (1, 1)


def test_a_caption_beats_its_list_entry_when_the_anchor_runs_past_the_section() -> None:
    report = (
        "List of Tables\n\nTable 3. Rent Burden by Region and Year\n\n# Findings\n\n"
        "Table 3. Rent Burden by Region and Year\n"
    )
    title = "Table 3. Rent Burden by Region and Year"

    assert _lines(locate(title, report, section="Table 3")) == (7, 7)
