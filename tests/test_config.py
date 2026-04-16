from pathlib import Path

import pytest

from manuscript_proofread.config import Config


def test_from_toml_defaults(tmp_path: Path):
    cfg_path = tmp_path / "proofread.toml"
    cfg_path.write_text("""
[project]
title = "T"

[paths]
chapters = "./ch"
output = "./out"

[corrections]
source = "json"
path = "./c.json"
""")
    (tmp_path / "ch").mkdir()
    cfg = Config.from_toml(cfg_path)
    assert cfg.project.title == "T"
    assert cfg.paths.chapters == (tmp_path / "ch").resolve()
    assert cfg.paths.output == (tmp_path / "out").resolve()
    assert cfg.corrections.path == (tmp_path / "c.json").resolve()


def test_validate_rejects_bad_source(tmp_path: Path):
    (tmp_path / "ch").mkdir()
    cfg_path = tmp_path / "proofread.toml"
    cfg_path.write_text("""
[paths]
chapters = "./ch"

[corrections]
source = "invalid"
""")
    cfg = Config.from_toml(cfg_path)
    errors = cfg.validate()
    assert any("source" in e for e in errors)


def test_validate_requires_path_for_json(tmp_path: Path):
    (tmp_path / "ch").mkdir()
    cfg_path = tmp_path / "proofread.toml"
    cfg_path.write_text("""
[paths]
chapters = "./ch"

[corrections]
source = "json"
""")
    cfg = Config.from_toml(cfg_path)
    errors = cfg.validate()
    assert any("corrections.path" in e for e in errors)


def test_validate_complains_when_chapters_missing(tmp_path: Path):
    cfg_path = tmp_path / "proofread.toml"
    cfg_path.write_text("""
[paths]
chapters = "./ch-does-not-exist"

[corrections]
source = "json"
path = "./c.json"
""")
    cfg = Config.from_toml(cfg_path)
    errors = cfg.validate()
    assert any("paths.chapters" in e for e in errors)


def test_from_toml_missing_file_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        Config.from_toml(tmp_path / "nope.toml")
