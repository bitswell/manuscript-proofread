"""TOML config schema for ``manuscript-proofread``."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


@dataclass
class ProjectConfig:
    title: str = "Untitled Manuscript"
    author: str = ""
    draft_label: str = "DRAFT"
    footer: str = ""


@dataclass
class PathsConfig:
    chapters: Path = Path("./chapters")
    output: Path = Path("./docs/proofread")


@dataclass
class CorrectionsConfig:
    source: str = "json"
    path: Optional[Path] = None
    base: Optional[str] = None
    head: Optional[str] = None
    original: Optional[Path] = None
    corrected: Optional[Path] = None


@dataclass
class GithubConfig:
    owner: str = ""
    repo: str = ""
    branch: str = "main"
    reviews_path: str = "reviews"
    oauth_proxy: str = ""
    client_id: str = ""
    pr_number: Optional[int] = None


@dataclass
class ThemeConfig:
    custom_css: Optional[Path] = None
    vars: Dict[str, str] = field(default_factory=dict)


@dataclass
class Config:
    project: ProjectConfig = field(default_factory=ProjectConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    corrections: CorrectionsConfig = field(default_factory=CorrectionsConfig)
    github: GithubConfig = field(default_factory=GithubConfig)
    theme: ThemeConfig = field(default_factory=ThemeConfig)
    base_dir: Path = field(default_factory=Path)

    @classmethod
    def from_toml(cls, path: str | Path) -> "Config":
        path = Path(path).resolve()
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        with open(path, "rb") as f:
            data = tomllib.load(f)
        return cls.from_dict(data, base_dir=path.parent)

    @classmethod
    def from_dict(cls, data: dict, base_dir: Path | None = None) -> "Config":
        base_dir = base_dir or Path.cwd()
        proj = data.get("project", {}) or {}
        paths = data.get("paths", {}) or {}
        corr = data.get("corrections", {}) or {}
        gh = data.get("github", {}) or {}
        theme = data.get("theme", {}) or {}

        def _resolve(p: str | None) -> Optional[Path]:
            if not p:
                return None
            pp = Path(p)
            return pp if pp.is_absolute() else (base_dir / pp).resolve()

        return cls(
            project=ProjectConfig(
                title=proj.get("title", "Untitled Manuscript"),
                author=proj.get("author", ""),
                draft_label=proj.get("draft_label", "DRAFT"),
                footer=proj.get("footer", ""),
            ),
            paths=PathsConfig(
                chapters=_resolve(paths.get("chapters", "./chapters")) or (base_dir / "chapters"),
                output=_resolve(paths.get("output", "./docs/proofread")) or (base_dir / "docs/proofread"),
            ),
            corrections=CorrectionsConfig(
                source=corr.get("source", "json"),
                path=_resolve(corr.get("path")),
                base=corr.get("base"),
                head=corr.get("head"),
                original=_resolve(corr.get("original")),
                corrected=_resolve(corr.get("corrected")),
            ),
            github=GithubConfig(
                owner=gh.get("owner", ""),
                repo=gh.get("repo", ""),
                branch=gh.get("branch", "main"),
                reviews_path=gh.get("reviews_path", "reviews"),
                oauth_proxy=gh.get("oauth_proxy", ""),
                client_id=gh.get("client_id", ""),
                pr_number=gh.get("pr_number"),
            ),
            theme=ThemeConfig(
                custom_css=_resolve(theme.get("custom_css")),
                vars=dict(theme.get("vars", {}) or {}),
            ),
            base_dir=base_dir,
        )

    def validate(self) -> list[str]:
        """Return a list of human-readable error messages, empty if valid."""
        errors: list[str] = []
        if self.corrections.source not in {"json", "git-diff", "dir-diff"}:
            errors.append(
                f"corrections.source must be 'json', 'git-diff', or 'dir-diff' "
                f"(got {self.corrections.source!r})"
            )
        if self.corrections.source == "json" and not self.corrections.path:
            errors.append("corrections.source = 'json' requires corrections.path")
        if self.corrections.source == "git-diff" and not (self.corrections.base and self.corrections.head):
            errors.append("corrections.source = 'git-diff' requires corrections.base and corrections.head")
        if self.corrections.source == "dir-diff" and not (self.corrections.original and self.corrections.corrected):
            errors.append("corrections.source = 'dir-diff' requires corrections.original and corrections.corrected")
        if not self.paths.chapters.exists():
            errors.append(f"paths.chapters does not exist: {self.paths.chapters}")
        return errors
