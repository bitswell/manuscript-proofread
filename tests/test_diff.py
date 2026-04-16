from manuscript_proofread.diff import compute_word_diff, extract_corrections_from_diff


def test_word_diff_equal_only():
    diff = compute_word_diff("hello world", "hello world")
    assert diff == [("equal", "hello world")]


def test_word_diff_simple_replace():
    diff = compute_word_diff("the cat sat", "the dog sat")
    ops = [op for op, _ in diff]
    assert "delete" in ops and "insert" in ops
    deletes = "".join(t for op, t in diff if op == "delete")
    inserts = "".join(t for op, t in diff if op == "insert")
    assert "cat" in deletes and "dog" in inserts


def test_extract_corrections_emits_one_per_change():
    orig = "She walked to the store today.\nShe bought bread."
    corr = "She walked to the shop today.\nShe bought bread."
    out = extract_corrections_from_diff(orig, corr)
    assert len(out) == 1
    c = out[0]
    assert c["original"] == "store"
    assert c["corrected"] == "shop"
    assert c["diff_line"] == 1
    assert c["comment"]


def test_extract_corrections_records_diff_line():
    orig = "First line.\nSecond line.\nThird typo."
    corr = "First line.\nSecond line.\nThird typo here."
    out = extract_corrections_from_diff(orig, corr)
    assert len(out) >= 1
    assert all(c["diff_line"] == 3 for c in out)


def test_extract_corrections_skips_unchanged():
    text = "no changes here\njust the same"
    assert extract_corrections_from_diff(text, text) == []
