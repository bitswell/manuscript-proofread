"""Chapter loading, paragraph processing, and word-based pagination."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Dict, List

from manuscript_proofread.markup import apply_correction_to_line

DEFAULT_WORDS_PER_PAGE = 320


def get_chapter_files(directory: str | Path) -> List[str]:
    """Sorted list of ``*.md`` filenames in ``directory`` (excluding README)."""
    d = Path(directory)
    return sorted(f.name for f in d.glob("*.md") if f.name.lower() != "readme.md")


def read_chapter(directory: str | Path, filename: str) -> str:
    """Read a chapter file and normalize smart quotes to straight quotes."""
    text = (Path(directory) / filename).read_text(encoding="utf-8")
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201C", '"').replace("\u201D", '"')
    return text


def chapter_display_name(filename: str) -> str:
    """``"01-the-arrival.md"`` -> ``"Chapter 1: The Arrival"``.

    ``00-*`` files are treated as the dedication.
    """
    stem = filename.replace(".md", "")
    parts = stem.split("-", 1)
    if len(parts) == 2:
        num, slug = parts
        try:
            n = int(num)
            if n == 0:
                return "Dedication"
            return f"Chapter {n}: {slug.replace('-', ' ').title()}"
        except ValueError:
            pass
    return stem.replace("-", " ").title()


def process_chapter(
    chapter_file: str,
    chapters_dir: str | Path,
    corrections: List[dict],
    words_per_page: int = DEFAULT_WORDS_PER_PAGE,
) -> List[Dict]:
    """Render a chapter into one or more paginated HTML pages.

    Each page is ``{"html": ..., "first_page": bool, "page_num": int,
    "total_pages": int, "paragraphs": [...]}``. Corrections are placed on
    the page containing their ``diff_line``; corrections without a
    ``diff_line`` (or whose line didn't match) are placed on whatever page
    contains a matching paragraph.
    """
    raw_text = read_chapter(chapters_dir, chapter_file)
    raw_lines = raw_text.split("\n")
    raw_lines = [re.sub(r" {2,}", " ", line) for line in raw_lines]

    body_start = 0
    if raw_lines and re.match(r"^\s*Chapter\s+", raw_lines[0], re.I):
        body_start = 1

    paragraphs: List[Dict] = []
    for idx in range(body_start, len(raw_lines)):
        line = raw_lines[idx].strip()
        if not line:
            continue
        line_num = idx + 1
        word_count = len(line.split())
        escaped = html.escape(line)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"\*(.+?)\*", r"<em>\1</em>", escaped)
        paragraphs.append({"line_num": line_num, "text": escaped, "word_count": word_count})

    if not paragraphs:
        return [{"html": "", "first_page": True, "page_num": 1, "total_pages": 1, "paragraphs": []}]

    pages: List[List[dict]] = []
    current: List[dict] = []
    current_words = 0
    for para in paragraphs:
        if para["word_count"] > words_per_page * 1.6:
            if current:
                pages.append(current)
                current = []
                current_words = 0
            pages.append([para])
            continue
        if current_words + para["word_count"] > words_per_page and current:
            pages.append(current)
            current = []
            current_words = 0
        current.append(para)
        current_words += para["word_count"]
    if current:
        pages.append(current)

    per_line: Dict[int, List[dict]] = {}
    fallback: List[dict] = []
    for corr in corrections:
        ln = corr.get("diff_line")
        if ln is None:
            fallback.append(corr)
        else:
            per_line.setdefault(ln, []).append(corr)

    placed: set = set()
    rendered: List[Dict] = []
    for page_idx, page_paras in enumerate(pages):
        first_page = page_idx == 0
        para_html_parts: List[str] = []
        for i, para in enumerate(page_paras):
            text = para["text"]
            for corr in per_line.get(para["line_num"], []):
                if corr.get("id") in placed:
                    continue
                new_text, applied = apply_correction_to_line(text, corr)
                if applied:
                    text = new_text
                    placed.add(corr.get("id"))
                else:
                    fallback.append(corr)
            text = text.replace("\n", "<br>")
            para_classes = []
            if first_page and i == 0:
                para_classes.append("chapter-opener")
            class_attr = f' class="{" ".join(para_classes)}"' if para_classes else ""
            para_html_parts.append(f"<p{class_attr}>{text}</p>")

        rendered.append({
            "html": "\n".join(para_html_parts),
            "first_page": first_page,
            "page_num": page_idx + 1,
            "total_pages": len(pages),
            "paragraphs": page_paras,
        })

    for corr in fallback:
        if corr.get("id") in placed:
            continue
        for page in rendered:
            new_html, applied = apply_correction_to_line(page["html"], corr)
            if applied:
                page["html"] = new_html
                placed.add(corr.get("id"))
                break

    return rendered
