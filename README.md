# manuscript-proofread

A static-site builder for reviewing manuscript corrections through GitHub pull requests.

The output is an editorial-desk interface — a leather clipboard with a manuscript on top, red proofreader's marks inline with the prose, and yellow sticky-note popovers for accepting or rejecting each correction. Decisions are persisted as PR review comments, so any reviewer with a GitHub account can use it without bespoke infrastructure.

This package extracts the reviewer UI from [bitswell/mike-allen](https://github.com/bitswell/mike-allen) so other manuscript projects can use the same workflow.

## Install

```bash
pip install manuscript-proofread
```

## Quickstart

```bash
manuscript-proofread init my-book
cd my-book
manuscript-proofread build
python -m http.server -d docs/proofread 8000
# open http://localhost:8000
```

`init` scaffolds:

```
my-book/
├── proofread.toml
├── chapters/
│   ├── 01-the-arrival.md
│   ├── 02-the-letter.md
│   └── 03-the-departure.md
└── corrections.json
```

## How it works

A *correction* is a small textual change with a comment explaining why. The CLI accepts corrections from three sources:

1. **A JSON file** — pre-authored corrections.
2. **A git diff** — extract corrections from the diff between two refs of your manuscript.
3. **A directory diff** — extract corrections by comparing two on-disk copies of your manuscript.

Whichever source you choose, the build:

1. Reads each chapter from `[paths].chapters`.
2. Applies the relevant corrections to each line, wrapping the original text in a clickable `<span class="correction">`.
3. Splits each chapter into ~320-word manuscript pages with editorial running headers.
4. Renders the result through the bundled template into `[paths].output/index.html`, alongside `style.css`, `runtime.js`, and `corrections.json`.

The runtime JavaScript (vanilla, no dependencies) handles auth, popovers, accept/reject, threaded comments, and posts each decision as a PR review comment tagged `<!-- REVIEW:APPROVED:correction-id -->` so that future builds can reconstruct the review state from the PR.

## Configuration: `proofread.toml`

```toml
[project]
title       = "Surface — The Beginning"
author      = "M.S. Allen"
draft_label = "DRAFT 3"
footer      = "Proofread by M.S. Allen"

[paths]
chapters = "./chapters"
output   = "./docs/proofread"

[corrections]
source = "json"                 # "json" | "git-diff" | "dir-diff"
path   = "./corrections.json"   # for source = "json"
# base = "main"; head = "HEAD"  # for source = "git-diff"
# original = "./a"; corrected = "./b"  # for source = "dir-diff"

[github]
owner        = "bitswell"
repo         = "mike-allen"
branch       = "main"
reviews_path = "reviews"
oauth_proxy  = "https://auth-proxy.example.workers.dev"  # optional
client_id    = "Iv1.xxxxxxxx"                            # optional
pr_number    = 16                                        # optional, enables PR mode

[theme]
custom_css = "./theme.css"      # optional, appended after bundled style.css

[theme.vars]                    # optional CSS variable overrides
paper = "#f4ecd8"
desk  = "#3d2817"
```

CLI flags override TOML values; see `manuscript-proofread build --help`.

## Python API

```python
from manuscript_proofread import build_site, Config
from manuscript_proofread.corrections import (
    corrections_from_json,
    corrections_from_git_diff,
    corrections_from_dir_diff,
)

config = Config.from_toml("proofread.toml")
corrections = corrections_from_json("./corrections.json")
build_site(config, corrections)
```

## Theming

The default look is a leather-and-paper editorial desk. Override CSS variables in `[theme.vars]` to retint, or supply a fully custom stylesheet via `custom_css` (appended after the bundled CSS so your rules win).

The most useful variables to override:

| Variable | Default | Purpose |
| --- | --- | --- |
| `paper` | `#f4ecd8` | Page background |
| `desk` | `#2a2219` | Body background behind pages |
| `leather` | `#4a3a28` | Sidebar |
| `rule-red` | `#b5281e` | Correction marks |
| `approve` | `#1e6038` | Approved corrections |
| `reject` | `#993340` | Rejected corrections |
| `font-body` | Crimson Pro | Manuscript body text |
| `font-hand` | Shadows Into Light Two | Editor's marginalia |

See `src/manuscript_proofread/assets/style.css` for the full list.

## Auth proxy

Anonymous reviewers cannot post comments to a GitHub PR — they need an OAuth token. The simplest way to obtain one in-browser is GitHub's [Device Flow](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps#device-flow), but its endpoints don't support CORS.

`auth-proxy/worker.js` is a tiny Cloudflare Worker that proxies the two endpoints with CORS headers attached. Deploy it once and reference it from `[github].oauth_proxy` in your config. See `auth-proxy/README.md` for setup.

If you don't deploy a proxy, reviewers fall back to entering a Personal Access Token directly.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check src tests
```

## License

MIT — see `LICENSE`.
