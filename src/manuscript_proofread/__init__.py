"""manuscript-proofread: editorial-desk static site for reviewing manuscript corrections."""

from manuscript_proofread.config import Config
from manuscript_proofread.corrections import (
    Correction,
    corrections_from_dir_diff,
    corrections_from_git_diff,
    corrections_from_json,
)
from manuscript_proofread.render import build_site

__all__ = [
    "Config",
    "Correction",
    "build_site",
    "corrections_from_dir_diff",
    "corrections_from_git_diff",
    "corrections_from_json",
]

__version__ = "0.1.0"
