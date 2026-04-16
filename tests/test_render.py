"""End-to-end build_site smoke test against the bundled examples."""
import json
import shutil
from pathlib import Path

from manuscript_proofread import build_site
from manuscript_proofread.config import Config
from manuscript_proofread.corrections import corrections_from_json


def _examples_root() -> Path:
    return Path(__file__).resolve().parent.parent / "examples"


def test_build_site_against_examples(tmp_path: Path):
    src = _examples_root()
    work = tmp_path / "work"
    shutil.copytree(src, work)

    cfg = Config.from_toml(work / "proofread.toml")
    cfg.paths.output = tmp_path / "out"
    chapter_corrections = corrections_from_json(cfg.corrections.path)
    index_path = build_site(cfg, chapter_corrections)

    assert index_path.exists()
    out = cfg.paths.output
    assert (out / "index.html").exists()
    assert (out / "style.css").exists()
    assert (out / "runtime.js").exists()
    assert (out / "corrections.json").exists()

    html = (out / "index.html").read_text(encoding="utf-8")
    # Branding placeholders should be filled in:
    assert "{{PROJECT_TITLE}}" not in html
    assert "{{PROJECT_AUTHOR}}" not in html
    assert "{{TOC}}" not in html
    assert "{{CHAPTERS}}" not in html
    assert "{{TOTAL_CORRECTIONS}}" not in html
    assert "{{GITHUB_CONFIG_JSON}}" not in html
    # Each correction's marker should be present
    payload = json.loads((out / "corrections.json").read_text())
    assert isinstance(payload, list)
    assert len(payload) >= 4
    for entry in payload:
        assert entry["id"]
        # Markup span should exist for it in the body
        assert f'data-id="{entry["id"]}"' in html


def test_runtime_config_injection(tmp_path: Path):
    src = _examples_root()
    work = tmp_path / "work"
    shutil.copytree(src, work)
    cfg = Config.from_toml(work / "proofread.toml")
    cfg.paths.output = tmp_path / "out"
    cfg.github.owner = "willem"
    cfg.github.repo = "lighthouse"
    chapter_corrections = corrections_from_json(cfg.corrections.path)
    build_site(cfg, chapter_corrections)
    html = (cfg.paths.output / "index.html").read_text(encoding="utf-8")
    assert '"owner": "willem"' in html
    assert '"repo": "lighthouse"' in html


def test_theme_overrides_emit_css_block(tmp_path: Path):
    src = _examples_root()
    work = tmp_path / "work"
    shutil.copytree(src, work)
    cfg = Config.from_toml(work / "proofread.toml")
    cfg.paths.output = tmp_path / "out"
    cfg.theme.vars = {"paper": "#ffffff", "desk": "#000000"}
    chapter_corrections = corrections_from_json(cfg.corrections.path)
    build_site(cfg, chapter_corrections)
    html = (cfg.paths.output / "index.html").read_text(encoding="utf-8")
    assert "--paper: #ffffff" in html
    assert "--desk: #000000" in html
