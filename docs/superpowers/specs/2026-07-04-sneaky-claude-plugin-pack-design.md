# sneaky-claude Plugin Pack — Design

Date: 2026-07-04

## Purpose

Fold the `sneaky-search` project (two CLIs — `scihub-fetch`, `annas-archive-fetch`)
and its `obtaining-books` skill into the existing `sneaky-claude` repo, and turn the
repo into an **installable Claude Code plugin marketplace** shipping two plugins.
Add a second retrieval skill (`obtaining-papers`) and make `scihub-fetch` download the
PDF to disk rather than print a URL.

The result: one repo that provides three bot-evading CLIs and a marketplace of Claude
skills/hooks for retrieving content Claude otherwise can't get — web pages (WebFetch
replacement), books, and papers.

## Decisions (from brainstorming)

- **Two plugins in one marketplace** — the invasive WebFetch-block hook is separated from
  the non-invasive retrieval skills, so installing book/paper skills never disables WebFetch.
- **Both CLIs + the skills merged** into `sneaky-claude`; `sneaky-fetch` and its hook stay.
- **Keep the standalone `_browser.py`** (no refactor onto `sneaky_claude.fetch`).
- **No install shell scripts** — distribution is the plugin marketplace + `uv tool install`.
  `install.sh` and `claude/settings.snippet.json` are deleted.

## Target repository layout

```
sneaky-claude/
  .claude-plugin/
    marketplace.json                     # marketplace "sneaky-claude", lists 2 plugins
  plugins/
    sneaky-fetch/                        # WebFetch replacement (invasive: disables WebFetch)
      .claude-plugin/plugin.json
      skills/sneaky-fetch/SKILL.md
      hooks/hooks.json
      hooks/block-webfetch.sh
    sneaky-tools/                        # retrieval skills (non-invasive)
      .claude-plugin/plugin.json
      skills/obtaining-books/SKILL.md
      skills/obtaining-papers/SKILL.md
  src/sneaky_claude/
    __init__.py cli.py fetch.py extract.py binary.py py.typed   # existing (sneaky-fetch)
    _browser.py     # standalone zendriver helper (from sneaky-search)
    _download.py    # NEW: shared atomic httpx downloader + helpers
    annas.py        # from annas_archive_fetch.py (uses ._browser, ._download)
    scihub.py       # from scihub_fetch.py, now DOWNLOADS the pdf (uses ._download)
  tests/
    test_fetch.py test_extract.py test_binary.py test_cli.py test_live_smoke.py  # existing
    test_urls.py test_parsers.py test_helpers.py                                 # merged
    fixtures/  article.html noisy.html  search.html md5.html ipfs_downloads.html
  pyproject.toml     # + selectolax dep; + scihub-fetch & annas-archive-fetch scripts
  README.md          # rewritten
  docs/ ...
  # DELETED: install.sh, claude/  (skill+hook moved into plugins/, snippet removed)
```

## Component: Python package & CLIs

One package `sneaky_claude` provides three console scripts via `[project.scripts]`:

```toml
[project.scripts]
sneaky-fetch = "sneaky_claude.cli:run"        # existing, unchanged
scihub-fetch = "sneaky_claude.scihub:main"    # NEW entry (module moved in)
annas-archive-fetch = "sneaky_claude.annas:main"  # NEW entry (module moved in)
```

- Add `selectolax` to `dependencies` (needed by `annas.py`; `zendriver`/`httpx` already present).
- `requires-python = ">=3.12,<3.13"` unchanged. The merged modules are 3.12-compatible.
- Build backend stays `uv_build`.
- `annas.py` import `from _browser import …` becomes `from ._browser import …`; download
  helpers come `from ._download import …`.

### `_download.py` (new, shared)

Extracted from the current `annas` module so `scihub` and `annas` share one atomic
downloader. Pure/thin functions:

- `looks_like_html(content_type, head: bytes) -> bool`
- `resolve_out_path(out, filename: str) -> Path`
- `derive_filename(url: str, fallback_stem: str, extension: str | None = None) -> str`
  (the `?filename=` param, else the URL's last path segment, else `<fallback_stem>[.ext]`)
- `async download_first_working(urls, out, *, timeout, fallback_stem, extension=None, filename=None) -> Path | None`
  Iterate `urls` in order; accept a `200`/`206` non-HTML response; stream to a `.part`
  temp then `os.replace` to the final path (atomic; unlink temp on error, skip to next
  URL). `filename` overrides derivation when provided; else `derive_filename` is used.

`annas.py` keeps `parse_search_results`, `parse_ipfs_downloads`, `parse_slow_download_paths`,
`resolve_slow_download_url`, `_gateway_urls_for`, `run_search`, `run_download`, kubo/daemon
helpers; it imports the download helpers from `._download` instead of defining them.

### `scihub.py` — now downloads the PDF

Behavior change: the current script prints the resolved iframe URL. It now downloads the
PDF to disk and prints the saved path.

CLI:
```
scihub-fetch <DOI> [--out DIR|FILE] [--base https://sci-hub.mobi] [--timeout N] [--no-headless]
```
- Positional `DOI` (bare DOI or a DOI URL).
- Keep the existing DOI → Sci-Hub page → iframe `src` (PDF URL) resolution.
- Then `download_first_working([pdf_url], out, timeout=…, fallback_stem=<doi>, extension="pdf",
  filename=f"{doi_sanitized}.pdf")` where `doi_sanitized` replaces `/` with `_`.
- Print the saved file path. Non-zero exit + stderr if the paper can't be resolved or the
  download fails.
- `--out` defaults to the cwd; a missing directory is created (via `resolve_out_path` +
  `mkdir(parents=True)` in the downloader).

## Component: marketplace & two plugins

### `.claude-plugin/marketplace.json` (repo root)

```json
{
  "name": "sneaky-claude",
  "owner": { "name": "Russ Webber", "email": "russ.webber@greenroomrobotics.com" },
  "plugins": [
    { "name": "sneaky-fetch", "source": "./plugins/sneaky-fetch",
      "description": "Bot-evading, JS-rendering WebFetch replacement (disables the built-in WebFetch)." },
    { "name": "sneaky-tools", "source": "./plugins/sneaky-tools",
      "description": "Skills for obtaining books and papers Claude can't get from open sources." }
  ]
}
```

### Plugin: `sneaky-fetch`

- `plugins/sneaky-fetch/.claude-plugin/plugin.json`: `name` `sneaky-fetch`, version,
  description, `"hooks": "./hooks/hooks.json"`.
- `skills/sneaky-fetch/SKILL.md` — moved verbatim from `claude/skills/sneaky-fetch/`.
- `hooks/hooks.json` — PreToolUse matcher `WebFetch` → command
  `bash "${CLAUDE_PLUGIN_ROOT}/hooks/block-webfetch.sh"`.
- `hooks/block-webfetch.sh` — moved from `claude/hooks/`; unchanged (exit 2 + stderr redirect).
- Installing this plugin is what disables WebFetch. Skill invoked as `/sneaky-fetch:sneaky-fetch`.

### Plugin: `sneaky-tools`

- `plugins/sneaky-tools/.claude-plugin/plugin.json`: `name` `sneaky-tools`, version, description.
  No hooks — installing it changes nothing about WebFetch.
- `skills/obtaining-books/SKILL.md` — moved from `~/.claude/skills/obtaining-books/`, with:
  - `Prerequisites` rewritten: drop the hardcoded `/home/russ/Devel/sneaky-search` path;
    `command -v annas-archive-fetch || uv tool install …` pointing at the sneaky-claude package.
  - The "Papers by DOI" aside removed; replaced by a pointer to the `obtaining-papers` skill.
- `skills/obtaining-papers/SKILL.md` — NEW (see below).
- Skills invoked as `/sneaky-tools:obtaining-books`, `/sneaky-tools:obtaining-papers`.

### New skill: `obtaining-papers`

- **Trigger (description):** need the full text (PDF) of a specific journal/conference paper
  that isn't freely available (not on arXiv, PubMed Central, the publisher's OA page, or a
  preprint server). Keywords: paper not found, paywalled paper, journal PDF, DOI, Sci-Hub.
- **Core principle:** a paper must first be resolved to its **DOI**; then `scihub-fetch <DOI>`
  downloads the PDF. Don't hand-crawl publisher/mirror pages.
- **Workflow:**
  1. Confirm the paper isn't freely available (arXiv / PMC / publisher OA) and not already on disk.
  2. **Resolve the DOI** — from the citation, the user, or a lookup (e.g. Crossref
     `https://api.crossref.org/works?query.bibliographic=<citation>&rows=1`, or a web search
     for the title + "doi"). A paper without a DOI → fall back to `obtaining-books` (title search).
  3. **Download:** `scihub-fetch <DOI> --out ./downloads` → prints the saved PDF path.
  4. If Sci-Hub doesn't have it, note that and stop (don't crawl mirrors).
- **Prerequisites:** `command -v scihub-fetch || uv tool install …` (same package as the books skill).
- Cross-references `obtaining-books` (for books / no-DOI works).

## Install story (no scripts)

```bash
# 1. add the marketplace (from a git host, or ./ locally)
/plugin marketplace add <sneaky-claude repo url>      # or:  /plugin marketplace add ./
# 2. install whichever plugins you want
/plugin install sneaky-tools@sneaky-claude            # book/paper skills — safe, no WebFetch change
/plugin install sneaky-fetch@sneaky-claude            # WebFetch replacement — disables built-in WebFetch
# 3. put the CLIs on PATH (one command)
uv tool install git+<repo url>                        # or: uv tool install --from <clone> sneaky-claude
```

The skills' `Prerequisites` sections also run `command -v <cli> || uv tool install …`, so the
CLIs self-bootstrap on first skill use if step 3 was skipped.

## Migration / cleanup

- Uninstall the old `sneaky-search` uv tool (it exposes duplicate `scihub-fetch` /
  `annas-archive-fetch` entry points that collide): `uv tool uninstall sneaky-search`, then
  `uv tool install` the merged `sneaky-claude`.
- The `~/Devel/sneaky-search` repo is superseded; its files are left in place (delete later),
  and the personal `~/.claude/skills/obtaining-books` skill is removed (now shipped by the plugin).

## Testing

- **Unit (existing + merged):** `uv run pytest`. Merged tests (`test_urls`, `test_parsers`,
  `test_helpers`) have imports rewritten to `sneaky_claude.annas` / `sneaky_claude.scihub` /
  `sneaky_claude._download`; three HTML fixtures copied into `tests/fixtures/`.
- **New scihub download test:** unit-test the DOI→filename sanitization (`10.1016/x` →
  `10.1016_x.pdf`); the network resolve+download is covered by a live smoke.
- **Live smokes:** `annas-archive-fetch` (book download, incl. no-CID slow fallback),
  `scihub-fetch <DOI> --out` (downloads a PDF), `sneaky-fetch` (existing smoke).
- **Plugin load:** `/plugin marketplace add ./` locally; confirm both plugins load and skills
  appear namespaced (`/sneaky-fetch:sneaky-fetch`, `/sneaky-tools:obtaining-books`,
  `/sneaky-tools:obtaining-papers`); confirm the WebFetch hook fires only with `sneaky-fetch` installed.

## Out of scope

- Refactoring `scihub`/`annas` onto `sneaky_claude.fetch` (kept standalone via `_browser.py`).
- A DOI-resolver tool — DOI resolution is guidance in the `obtaining-papers` skill, not code.
- Membership "fast partner" Sci-Hub/Anna's downloads; non-IPFS/waitlisted Anna's mirrors
  (only Anna's no-waitlist slow-partner fallback, already implemented).
- Deleting the old `sneaky-search` repo (left to the user).
