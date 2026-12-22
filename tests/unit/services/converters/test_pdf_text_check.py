from lib.services.converters.pdf_text_check import count_lost_lines

LINE = "Policymakers have increasingly called for policy guided by evidence."
OTHER = "The committee made recommendations to the chancellor of the district."


def test_markup_spacing_and_split_words_do_not_count_as_lost():
    pdf_text = (
        "Policymakers have increas-\u00adingly called for policy guided by evidence."
    )
    markdown = f"- **{LINE[:12]}**{LINE[12:]}<br>"

    assert count_lost_lines(markdown, pdf_text) == 0


def test_a_line_interrupted_by_a_footnote_is_still_present():
    markdown = f"{LINE[:30]} 12 See the appendix. {LINE[30:]}"

    assert count_lost_lines(markdown, LINE) == 0


def test_counts_each_missing_body_line():
    assert count_lost_lines("Nothing here", f"{LINE}\r\n{OTHER}") == 2
    assert count_lost_lines(LINE, f"{LINE}\r\n{OTHER}") == 1


def test_ignores_running_headers_contents_entries_and_short_lines():
    pdf_text = "\n".join(
        [
            *[LINE] * 3,
            "Chapter One: How the committee was formed ........................ 12",
            "Short line",
        ]
    )

    assert count_lost_lines("Nothing here", pdf_text) == 0


def test_text_inside_an_embedded_image_is_not_the_document():
    hidden = "".join(c for c in LINE if c.isalpha())

    assert count_lost_lines(f"![](data:image/png;base64,{hidden})", LINE) == 1


def test_an_escaped_tag_in_the_text_is_not_a_loss():
    pdf_text = "Set <a><b><c><d><e><f><g><h><i><j><k><l><m><n><o> in the form"
    markdown = pdf_text.replace("<", "&lt;")

    assert count_lost_lines(markdown, pdf_text) == 0
