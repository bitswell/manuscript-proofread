"""``manuscript-proofread`` CLI: ``build``, ``init``, ``check``."""

from __future__ import annotations

import shutil
import sys
from importlib import resources
from pathlib import Path
from typing import Optional

import click

from manuscript_proofread.config import Config
from manuscript_proofread.corrections import (
    corrections_from_dir_diff,
    corrections_from_git_diff,
    corrections_from_json,
)
from manuscript_proofread.render import build_site


def _load_config(config_path: Optional[str]) -> Config:
    if config_path:
        return Config.from_toml(config_path)
    default = Path("proofread.toml")
    if default.exists():
        return Config.from_toml(default)
    return Config(base_dir=Path.cwd())


def _resolve_corrections(config: Config) -> dict:
    src = config.corrections.source
    if src == "json":
        return corrections_from_json(config.corrections.path)
    if src == "git-diff":
        return corrections_from_git_diff(
            config.corrections.base, config.corrections.head, cwd=config.base_dir,
        )
    if src == "dir-diff":
        return corrections_from_dir_diff(
            config.corrections.original, config.corrections.corrected,
        )
    raise click.ClickException(f"Unknown corrections source: {src}")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(package_name="manuscript-proofread")
def main() -> None:
    """Build and inspect manuscript-proofread sites."""


@main.command()
@click.option("-c", "--config", "config_path", type=click.Path(dir_okay=False),
              help="Path to proofread.toml (default: ./proofread.toml).")
@click.option("--chapters", "chapters_dir", type=click.Path(file_okay=False, exists=True),
              help="Override [paths].chapters.")
@click.option("-o", "--out", "output_dir", type=click.Path(file_okay=False),
              help="Override [paths].output.")
@click.option("--corrections", "corrections_path", type=click.Path(dir_okay=False),
              help="Use a JSON corrections file (overrides [corrections]).")
@click.option("--git-diff", "git_diff", help="REF..REF for git-diff corrections source.")
@click.option("--dir-diff", "dir_diff", nargs=2, type=click.Path(file_okay=False),
              help="ORIGINAL CORRECTED directories for dir-diff corrections source.")
@click.option("--pr", "pr_number", type=int, help="GitHub PR number (enables PR mode).")
@click.option("--owner", help="Override [github].owner.")
@click.option("--repo", help="Override [github].repo.")
@click.option("--branch", help="Override [github].branch.")
@click.option("--oauth-proxy", help="Override [github].oauth_proxy.")
@click.option("--client-id", help="Override [github].client_id.")
def build(
    config_path: Optional[str],
    chapters_dir: Optional[str],
    output_dir: Optional[str],
    corrections_path: Optional[str],
    git_diff: Optional[str],
    dir_diff: Optional[tuple],
    pr_number: Optional[int],
    owner: Optional[str],
    repo: Optional[str],
    branch: Optional[str],
    oauth_proxy: Optional[str],
    client_id: Optional[str],
) -> None:
    """Generate the proofreading site."""
    config = _load_config(config_path)

    if chapters_dir:
        config.paths.chapters = Path(chapters_dir).resolve()
    if output_dir:
        config.paths.output = Path(output_dir).resolve()
    if corrections_path:
        config.corrections.source = "json"
        config.corrections.path = Path(corrections_path).resolve()
    elif git_diff:
        if ".." not in git_diff:
            raise click.ClickException("--git-diff expects REF..REF")
        base, head = git_diff.split("..", 1)
        config.corrections.source = "git-diff"
        config.corrections.base = base
        config.corrections.head = head
    elif dir_diff:
        config.corrections.source = "dir-diff"
        config.corrections.original = Path(dir_diff[0]).resolve()
        config.corrections.corrected = Path(dir_diff[1]).resolve()

    if pr_number is not None:
        config.github.pr_number = pr_number
    if owner:
        config.github.owner = owner
    if repo:
        config.github.repo = repo
    if branch:
        config.github.branch = branch
    if oauth_proxy:
        config.github.oauth_proxy = oauth_proxy
    if client_id:
        config.github.client_id = client_id

    errors = config.validate()
    if errors:
        for err in errors:
            click.echo(f"  - {err}", err=True)
        raise click.ClickException("Invalid configuration.")

    chapter_corrections = _resolve_corrections(config)
    if not chapter_corrections:
        click.echo("No corrections found. Nothing to build.", err=True)
        sys.exit(0)

    index_path = build_site(config, chapter_corrections)
    total = sum(len(v) for v in chapter_corrections.values())
    click.echo(
        f"Wrote {index_path} ({total} correction(s) across "
        f"{len(chapter_corrections)} chapter(s))."
    )


@main.command()
@click.argument("directory", type=click.Path(file_okay=False), default=".")
def init(directory: str) -> None:
    """Scaffold a new manuscript-proofread project in DIRECTORY."""
    target = Path(directory).resolve()
    target.mkdir(parents=True, exist_ok=True)

    examples = resources.files("manuscript_proofread.assets").joinpath("examples")
    if not examples.is_dir():
        raise click.ClickException(
            "Example scaffold missing from package; reinstall manuscript-proofread."
        )

    for entry in examples.iterdir():
        dest = target / entry.name
        if dest.exists():
            click.echo(f"  skip (exists): {dest.relative_to(target.parent)}")
            continue
        if entry.is_dir():
            shutil.copytree(entry, dest)
        else:
            shutil.copyfile(entry, dest)
        click.echo(f"  wrote: {dest.relative_to(target.parent)}")
    click.echo(f"\nNext: cd {directory} && manuscript-proofread build")


@main.command()
@click.option("-c", "--config", "config_path", type=click.Path(dir_okay=False),
              help="Path to proofread.toml (default: ./proofread.toml).")
def check(config_path: Optional[str]) -> None:
    """Validate a config file and its referenced paths."""
    config = _load_config(config_path)
    errors = config.validate()
    if errors:
        click.echo("Configuration errors:", err=True)
        for err in errors:
            click.echo(f"  - {err}", err=True)
        sys.exit(1)
    click.echo("Configuration OK.")
    click.echo(f"  project   : {config.project.title} by {config.project.author}")
    click.echo(f"  chapters  : {config.paths.chapters}")
    click.echo(f"  output    : {config.paths.output}")
    click.echo(f"  source    : {config.corrections.source}")


if __name__ == "__main__":
    main()
