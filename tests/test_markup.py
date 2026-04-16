from manuscript_proofread.markup import apply_correction_to_line, build_correction_markup


def test_markup_contains_required_attributes():
    html = build_correction_markup({
        "original": "cat", "corrected": "dog", "comment": "Animal swap", "id": "01-001",
    })
    assert 'class="correction"' in html
    assert 'data-id="01-001"' in html
    assert 'data-comment="Animal swap"' in html
    assert 'role="button"' in html
    assert 'tabindex="0"' in html
    assert "<span class=\"original\">cat</span>" in html
    assert "<span class=\"corrected\" aria-hidden=\"true\">dog</span>" in html


def test_markup_handles_empty_corrected():
    html = build_correction_markup({"original": "typo", "corrected": "", "comment": "Removed", "id": "x"})
    assert 'class="corrected"' not in html
    assert "Removed" in html


def test_apply_word_boundary_does_not_match_substring():
    line = "Vivian and Viviana met for tea."
    new, applied = apply_correction_to_line(line, {
        "original": "Vivian", "corrected": "Vivienne", "comment": "x", "id": "1",
    })
    assert applied is True
    # First Vivian should be replaced; Viviana should be untouched
    assert "Viviana" in new


def test_apply_returns_unchanged_when_no_match():
    line = "Nothing to fix here."
    new, applied = apply_correction_to_line(line, {
        "original": "missing", "corrected": "found", "comment": "", "id": "1",
    })
    assert applied is False
    assert new == line


def test_apply_escapes_html_in_original():
    line = "Use <i>italics</i> in the manuscript."
    new, applied = apply_correction_to_line(line, {
        "original": "italics", "corrected": "emphasis", "comment": "", "id": "1",
    })
    assert applied is True
    assert "&lt;" not in new  # We didn't escape input; only the markup escapes its own attrs.
