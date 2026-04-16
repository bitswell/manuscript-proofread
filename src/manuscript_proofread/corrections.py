"""Correction sources: JSON, git diff, directory diff, plus auto-comment heuristics."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from manuscript_proofread.chapters import get_chapter_files, read_chapter
from manuscript_proofread.diff import extract_corrections_from_diff


@dataclass
class Correction:
    """A single proofreading correction.

    ``id`` is assigned by the renderer when not provided.
    ``diff_line`` is a 1-based line number in the corrected chapter file
    (used to place the markup on the right manuscript page).
    """

    original: str
    corrected: str = ""
    comment: str = ""
    id: str = ""
    diff_line: Optional[int] = None
    context_before: str = ""
    context_after: str = ""
    extras: Dict[str, object] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "Correction":
        known = {"original", "corrected", "comment", "id", "diff_line",
                 "context_before", "context_after"}
        extras = {k: v for k, v in data.items() if k not in known}
        return cls(
            original=data.get("original", ""),
            corrected=data.get("corrected", ""),
            comment=data.get("comment", ""),
            id=data.get("id", ""),
            diff_line=data.get("diff_line"),
            context_before=data.get("context_before", ""),
            context_after=data.get("context_after", ""),
            extras=extras,
        )

    def to_dict(self) -> dict:
        out = {"original": self.original}
        if self.corrected:
            out["corrected"] = self.corrected
        if self.comment:
            out["comment"] = self.comment
        if self.id:
            out["id"] = self.id
        if self.diff_line is not None:
            out["diff_line"] = self.diff_line
        if self.context_before:
            out["context_before"] = self.context_before
        if self.context_after:
            out["context_after"] = self.context_after
        out.update(self.extras)
        return out


def auto_comment(original: str, corrected: str) -> str:
    """Generate a short human-readable comment describing the change."""
    if not corrected:
        return "Removed"
    if not original:
        return "Inserted"

    ol = original.lower()
    cl = corrected.lower()

    if ol == cl:
        return "Capitalization fix"
    if ol in cl or cl in ol:
        return "Missing character(s)" if len(corrected) > len(original) else "Extra character(s)"
    if sorted(ol) == sorted(cl):
        return "Transposed letters"
    if original[:1].isupper() and corrected[:1].isupper():
        return "Name correction"
    if any(c.isdigit() for c in original) and any(c.isdigit() for c in corrected):
        return "Date/number correction"
    return "Correction"


def corrections_from_json(path: str | Path) -> Dict[str, List[dict]]:
    """Load corrections from a JSON file. Accepts both shapes:

    1. ``{"01-foo.md": [{...}], ...}`` (canonical mapping)
    2. ``[{"chapter": "01-foo", ...}, ...]`` (flat array re-emitted by the build)
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        out: Dict[str, List[dict]] = {}
        for entry in data:
            chap = entry.get("chapter") or ""
            if not chap:
                continue
            if not chap.endswith(".md"):
                chap = chap + ".md"
            out.setdefault(chap, []).append({k: v for k, v in entry.items() if k != "chapter"})
        return out
    raise ValueError(f"Unsupported corrections JSON shape in {path}")


def corrections_from_dir_diff(base_dir: str | Path, head_dir: str | Path) -> Dict[str, List[dict]]:
    """Extract corrections by diffing two directories of chapter files."""
    base_dir = Path(base_dir)
    head_dir = Path(head_dir)
    base_files = set(get_chapter_files(base_dir))
    head_files = set(get_chapter_files(head_dir))

    out: Dict[str, List[dict]] = {}
    for chapter_file in sorted(base_files | head_files):
        base_text = read_chapter(base_dir, chapter_file) if chapter_file in base_files else ""
        head_text = read_chapter(head_dir, chapter_file) if chapter_file in head_files else ""
        if base_text == head_text:
            continue
        corrs = extract_corrections_from_diff(base_text, head_text)
        if corrs:
            out[chapter_file] = corrs
    return out


def corrections_from_git_diff(
    base_ref: str,
    head_ref: str,
    chapters_subpath: str = "chapters",
    cwd: Optional[str | Path] = None,
) -> Dict[str, List[dict]]:
    """Extract corrections by diffing two git refs.

    ``chapters_subpath`` is the path within the repo where chapter files live.
    """
    cwd_str = str(cwd) if cwd else None
    base_files = set(_git_list_chapters(base_ref, chapters_subpath, cwd_str))
    head_files = set(_git_list_chapters(head_ref, chapters_subpath, cwd_str))

    out: Dict[str, List[dict]] = {}
    for chapter_file in sorted(base_files | head_files):
        base_text = _git_show_file(base_ref, f"{chapters_subpath}/{chapter_file}", cwd_str) or ""
        head_text = _git_show_file(head_ref, f"{chapters_subpath}/{chapter_file}", cwd_str) or ""
        if base_text == head_text:
            continue
        corrs = extract_corrections_from_diff(base_text, head_text)
        if corrs:
            out[chapter_file] = corrs
    return out


def get_head_sha(ref: str, cwd: Optional[str | Path] = None) -> Optional[str]:
    """Resolve ``ref`` to its full SHA via ``git rev-parse``."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", ref], capture_output=True, text=True,
            cwd=str(cwd) if cwd else None,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _normalize_quotes(text: str) -> str:
    return (text
            .replace("\u2018", "'").replace("\u2019", "'")
            .replace("\u201C", '"').replace("\u201D", '"'))


def _git_show_file(ref: str, filepath: str, cwd: Optional[str]) -> Optional[str]:
    try:
        result = subprocess.run(
            ["git", "show", f"{ref}:{filepath}"],
            capture_output=True, text=True, cwd=cwd,
        )
        if result.returncode == 0:
            return _normalize_quotes(result.stdout)
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _git_list_chapters(ref: str, chapters_subpath: str, cwd: Optional[str]) -> List[str]:
    try:
        result = subprocess.run(
            ["git", "ls-tree", "--name-only", f"{ref}:{chapters_subpath}/"],
            capture_output=True, text=True, cwd=cwd,
        )
        if result.returncode == 0:
            files = [
                f.strip() for f in result.stdout.strip().split("\n")
                if f.strip().endswith(".md")
            ]
            return sorted(f for f in files if f.lower() != "readme.md")
    except (OSError, subprocess.SubprocessError):
        pass
    return []
