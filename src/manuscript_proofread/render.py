"""Render the static proofreading site from a Config + corrections mapping."""

from __future__ import annotations

import datetime
import html
import json
import re
import shutil
from importlib import resources
from pathlib import Path
from typing import Dict, List, Optional

from manuscript_proofread.chapters import (
    chapter_display_name,
    get_chapter_files,
    process_chapter,
)
from manuscript_proofread.config import Config
from manuscript_proofread.corrections import get_head_sha


def _asset(name: str) -> str:
    """Read a packaged asset (template.html / style.css / runtime.js) as text."""
    return resources.files("manuscript_proofread.assets").joinpath(name).read_text(encoding="utf-8")


def _author_header(config: Config) -> str:
    """Right-side running header text: ``ALLEN \u2014 SURFACE``."""
    surname = (config.project.author.split() or [""])[-1].upper()
    title_word = re.split(r"[\s\u2014\u2013\-:]+", config.project.title.strip(), maxsplit=1)[0].upper()
    if surname and title_word:
        return f"{surname} \u2014 {title_word}"
    return surname or title_word or "MANUSCRIPT"


def _theme_overrides(config: Config) -> str:
    """Return a ``<style>`` block injecting CSS variable overrides, or empty."""
    if not config.theme.vars:
        return ""
    decls = "\n".join(f"  --{k}: {v};" for k, v in config.theme.vars.items())
    return f"<style>:root{{\n{decls}\n}}</style>"


def _custom_css_link(config: Config, output_dir: Path) -> str:
    """Copy a custom stylesheet into the output dir and return a ``<link>`` tag for it."""
    src = config.theme.custom_css
    if not src or not Path(src).exists():
        return ""
    dest = output_dir / "custom.css"
    shutil.copyfile(src, dest)
    return '<link rel="stylesheet" href="custom.css">'


def _build_toc(config: Config, chapter_corrections: Dict[str, List[dict]]) -> str:
    items = []
    for cf in get_chapter_files(config.paths.chapters):
        slug = cf.replace(".md", "")
        name = chapter_display_name(cf)
        count = len(chapter_corrections.get(cf, []))
        badge = f'<span class="correction-count">{count}</span>' if count > 0 else ""
        active_cls = " has-corrections" if count > 0 else ""
        items.append(f'<a href="#{slug}" class="toc-item{active_cls}">{name}{badge}</a>')
    return "\n".join(items)


def _build_chapters(config: Config, chapter_corrections: Dict[str, List[dict]]) -> str:
    author_header = _author_header(config)
    sections: List[str] = []
    for cf in get_chapter_files(config.paths.chapters):
        slug = cf.replace(".md", "")
        name = chapter_display_name(cf)
        corrections = chapter_corrections.get(cf, [])
        count = len(corrections)
        pages = process_chapter(cf, config.paths.chapters, corrections)
        if not pages:
            continue

        chap_match = re.match(r"(\d+)", slug)
        chap_num = int(chap_match.group(1)) if chap_match else 0

        title_match = re.match(r"^Chapter\s+\d+\s*[:.]?\s*(.*)$", name, re.I)
        title_text = title_match.group(1) if title_match else name

        for page in pages:
            page_num = page["page_num"]
            total_pages = page["total_pages"]
            section_id = slug if page_num == 1 else f"{slug}-p{page_num}"
            header_right = (
                f"CH. {chap_num} \u00b7 PAGE {page_num} OF {total_pages}"
                if chap_num else f"PAGE {page_num} OF {total_pages}"
            )
            title_block = ""
            if page["first_page"]:
                summary = ""
                if count > 0:
                    s = "s" if count != 1 else ""
                    summary = f'<div class="chapter-correction-summary">{count} correction{s} in this chapter</div>'
                title_block = f"""
                <div class="chapter-title-block">
                    <div class="chapter-number">Chapter {chap_num}</div>
                    <h2 class="chapter-title">{html.escape(title_text)}</h2>
                    <div class="chapter-rule"></div>
                    {summary}
                </div>"""
            sections.append(f"""
            <section class="chapter sheet" id="{section_id}" data-chapter="{slug}" data-page="{page_num}">
                <div class="sheet-header">
                    <span class="sheet-header-left">{html.escape(author_header)}</span>
                    <span class="sheet-header-right">{html.escape(header_right)}</span>
                </div>
                {title_block}
                <div class="manuscript-text">
                    {page['html']}
                </div>
                <div class="sheet-footer">\u2014 {page_num} \u2014</div>
            </section>
            """)
    return "\n".join(sections)


def _flatten_corrections(
    chapter_corrections: Dict[str, List[dict]],
    pr_mode: bool,
) -> List[dict]:
    out: List[dict] = []
    for chapter_file, corrs in sorted(chapter_corrections.items()):
        for corr in corrs:
            entry = {
                "id": corr.get("id", ""),
                "chapter": chapter_file.replace(".md", ""),
                "original": corr["original"],
                "corrected": corr.get("corrected", ""),
                "comment": corr.get("comment", ""),
            }
            if pr_mode:
                entry["path"] = f"chapters/{chapter_file}"
                entry["line"] = corr.get("diff_line")
            out.append(entry)
    return out


def _build_corrections_payload(
    config: Config,
    chapter_corrections: Dict[str, List[dict]],
) -> dict | list:
    pr_mode = config.github.pr_number is not None
    flat = _flatten_corrections(chapter_corrections, pr_mode)
    if not pr_mode:
        return flat

    head_sha = get_head_sha(config.github.branch, cwd=config.base_dir) or ""
    meta = {
        "pr_number": config.github.pr_number,
        "repo_owner": config.github.owner,
        "repo_name": config.github.repo,
        "head_sha": head_sha,
        "generated_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if config.github.oauth_proxy:
        meta["oauth_proxy"] = config.github.oauth_proxy
    if config.github.client_id:
        meta["client_id"] = config.github.client_id
    return {"meta": meta, "corrections": flat}


def _runtime_config_json(config: Config) -> str:
    """JSON literal for the runtime ``window.PROOFREAD_CONFIG`` block."""
    payload = {
        "owner": config.github.owner,
        "repo": config.github.repo,
        "branch": config.github.branch,
        "reviews_path": config.github.reviews_path,
    }
    return json.dumps(payload, indent=2)


def _assign_ids(chapter_corrections: Dict[str, List[dict]]) -> None:
    """Mutate corrections to add ``id`` fields when missing."""
    for chapter_file, corrs in chapter_corrections.items():
        stem = chapter_file.replace(".md", "")
        for i, corr in enumerate(corrs, 1):
            if not corr.get("id"):
                corr["id"] = f"{stem}-{i:03d}"


def build_site(
    config: Config,
    chapter_corrections: Dict[str, List[dict]],
    output_dir: Optional[Path] = None,
) -> Path:
    """Render the proofreading site to ``config.paths.output`` (or ``output_dir``).

    Returns the path to the generated ``index.html``.
    """
    out = Path(output_dir) if output_dir else config.paths.output
    out.mkdir(parents=True, exist_ok=True)

    _assign_ids(chapter_corrections)

    total = sum(len(v) for v in chapter_corrections.values())
    toc_html = _build_toc(config, chapter_corrections)
    chapters_html = _build_chapters(config, chapter_corrections)
    payload = _build_corrections_payload(config, chapter_corrections)

    (out / "corrections.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    (out / "style.css").write_text(_asset("style.css"), encoding="utf-8")
    (out / "runtime.js").write_text(_asset("runtime.js"), encoding="utf-8")

    template = _asset("template.html")
    custom_css_link = _custom_css_link(config, out)
    rendered = (
        template
        .replace("{{TOC}}", toc_html)
        .replace("{{CHAPTERS}}", chapters_html)
        .replace("{{TOTAL_CORRECTIONS}}", str(total))
        .replace("{{PROJECT_TITLE}}", html.escape(config.project.title))
        .replace("{{PROJECT_AUTHOR}}", html.escape(config.project.author))
        .replace("{{PROJECT_DRAFT_LABEL}}", html.escape(config.project.draft_label))
        .replace("{{PROJECT_FOOTER}}", html.escape(config.project.footer or f"Proofread by {config.project.author}"))
        .replace("{{THEME_OVERRIDES}}", _theme_overrides(config))
        .replace("{{CUSTOM_CSS_LINK}}", custom_css_link)
        .replace("{{GITHUB_CONFIG_JSON}}", _runtime_config_json(config))
    )

    index_path = out / "index.html"
    index_path.write_text(rendered, encoding="utf-8")
    return index_path
