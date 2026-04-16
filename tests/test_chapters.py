from manuscript_proofread.chapters import (
    chapter_display_name,
    get_chapter_files,
    process_chapter,
)


def test_display_name_dedication():
    assert chapter_display_name("00-dedication.md") == "Dedication"


def test_display_name_numbered():
    assert chapter_display_name("01-the-arrival.md") == "Chapter 1: The Arrival"


def test_display_name_unnumbered():
    assert chapter_display_name("epilogue.md") == "Epilogue"


def test_get_chapter_files_skips_readme(tmp_path):
    (tmp_path / "01-foo.md").write_text("Chapter 1: Foo\n\nBody.\n")
    (tmp_path / "02-bar.md").write_text("Chapter 2: Bar\n\nBody.\n")
    (tmp_path / "README.md").write_text("# Readme")
    assert get_chapter_files(tmp_path) == ["01-foo.md", "02-bar.md"]


def test_process_chapter_returns_at_least_one_page(tmp_path):
    (tmp_path / "01-foo.md").write_text("Chapter 1: Foo\n\nThis is a paragraph.\n")
    pages = process_chapter("01-foo.md", tmp_path, [])
    assert len(pages) >= 1
    assert pages[0]["first_page"] is True
    assert pages[0]["page_num"] == 1


def test_process_chapter_paginates_long_text(tmp_path):
    paragraphs = ["Word " * 100 for _ in range(20)]  # ~2000 words total
    body = "\n".join(["Chapter 1: Big"] + paragraphs)
    (tmp_path / "01-big.md").write_text(body)
    pages = process_chapter("01-big.md", tmp_path, [], words_per_page=320)
    assert len(pages) >= 2
    assert pages[0]["total_pages"] == len(pages)


def test_process_chapter_inserts_correction_markup(tmp_path):
    (tmp_path / "01.md").write_text("Chapter 1\n\nThe lightouse stood tall.\n")
    pages = process_chapter("01.md", tmp_path, [
        {"original": "lightouse", "corrected": "lighthouse", "comment": "fix", "id": "01-001",
         "diff_line": 3},
    ])
    assert any('class="correction"' in p["html"] for p in pages)
