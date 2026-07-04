# sneaky-claude Plugin Pack Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Merge the `sneaky-search` CLIs (`scihub-fetch`, `annas-archive-fetch`) and its `obtaining-books` skill into `sneaky-claude`, turn the repo into a two-plugin Claude marketplace, make `scihub-fetch` download the PDF, and add an `obtaining-papers` skill.

**Architecture:** One `sneaky_claude` Python package exposes three CLIs; a shared `_download.py` provides the atomic httpx downloader used by both `annas` and `scihub`. The repo doubles as a plugin marketplace (`.claude-plugin/marketplace.json`) shipping two plugins: `sneaky-fetch` (WebFetch-replacement skill + PreToolUse hook) and `sneaky-tools` (`obtaining-books` + `obtaining-papers` skills, no hook). Install = `/plugin` + `uv tool install`; no shell scripts.

**Tech Stack:** Python 3.12 (pinned), uv + uv_build, zendriver, httpx, selectolax, trafilatura, pytest/pytest-asyncio. Claude Code plugins/marketplace.

## Global Constraints

- `requires-python = ">=3.12,<3.13"`; build backend `uv_build`; src layout, package `sneaky_claude` (new modules auto-included).
- Runtime deps: existing (`httpx`, `markdownify`, `trafilatura`, `zendriver`) plus `selectolax`. kubo is a subprocess, never a dep.
- Three console scripts: `sneaky-fetch = sneaky_claude.cli:run` (unchanged), `scihub-fetch = sneaky_claude.scihub:main`, `annas-archive-fetch = sneaky_claude.annas:main`.
- Marketplace name `sneaky-claude`; plugins `sneaky-fetch` and `sneaky-tools`; the WebFetch hook lives ONLY in `sneaky-fetch`.
- No install shell scripts: `install.sh` and `claude/settings.snippet.json` are deleted.
- Source repo for moves: `/home/russ/Devel/sneaky-search/`. Target repo: `/home/russ/Devel/sneaky-claude/`.
- Self-bootstrap install source used in skills: `uv tool install --from "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/marketplaces/sneaky-claude" sneaky-claude` (the marketplace clone path).
- Commit after each task. Work on a feature branch (Task 1 creates it).

---

### Task 1: Package the two CLIs into `sneaky_claude`

**Files:**
- Create: `src/sneaky_claude/_browser.py`, `src/sneaky_claude/annas.py`, `src/sneaky_claude/scihub.py`
- Create: `tests/test_urls.py`, `tests/test_parsers.py`, `tests/test_helpers.py`
- Create: `tests/fixtures/{search.html,md5.html,ipfs_downloads.html}`
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: package modules `sneaky_claude.annas` (with `main`, `parse_search_results`, `parse_ipfs_downloads`, `parse_slow_download_paths`, `_gateway_urls_for`, `looks_like_html`, `resolve_out_path`, `derive_filename`, `run_search`, `run_download`, …) and `sneaky_claude.scihub` (`main`, `resolve`); console scripts `annas-archive-fetch`, `scihub-fetch`.

- [ ] **Step 1: Create a feature branch**

```bash
cd /home/russ/Devel/sneaky-claude
git checkout -b feat/merge-sneaky-search-plugin-pack
```

- [ ] **Step 2: Copy the modules, tests, and fixtures verbatim**

```bash
cd /home/russ/Devel/sneaky-claude
SRC=/home/russ/Devel/sneaky-search
cp "$SRC/_browser.py"            src/sneaky_claude/_browser.py
cp "$SRC/annas_archive_fetch.py" src/sneaky_claude/annas.py
cp "$SRC/scihub_fetch.py"        src/sneaky_claude/scihub.py
cp "$SRC/tests/test_urls.py"     tests/test_urls.py
cp "$SRC/tests/test_parsers.py"  tests/test_parsers.py
cp "$SRC/tests/test_helpers.py"  tests/test_helpers.py
cp "$SRC/tests/fixtures/search.html"         tests/fixtures/search.html
cp "$SRC/tests/fixtures/md5.html"            tests/fixtures/md5.html
cp "$SRC/tests/fixtures/ipfs_downloads.html" tests/fixtures/ipfs_downloads.html
```

- [ ] **Step 3: Fix the `_browser` import in `annas.py`** (it uses a top-level import)

Edit `src/sneaky_claude/annas.py`: change
```python
from _browser import browser_session, fetch_html
```
to
```python
from ._browser import browser_session, fetch_html
```

- [ ] **Step 4: Rewrite the test imports** to the package paths

In `tests/test_urls.py`, change the import line:
```python
from annas_archive_fetch import build_search_url, DEFAULT_BASE, md5_from_arg, derive_filename
```
to
```python
from sneaky_claude.annas import build_search_url, DEFAULT_BASE, md5_from_arg, derive_filename
```

In `tests/test_parsers.py`, change:
```python
from annas_archive_fetch import (
    parse_search_results,
    parse_ipfs_downloads,
    parse_slow_download_paths,
)
```
to
```python
from sneaky_claude.annas import (
    parse_search_results,
    parse_ipfs_downloads,
    parse_slow_download_paths,
)
```

In `tests/test_helpers.py`, change:
```python
from annas_archive_fetch import looks_like_html, resolve_out_path, _gateway_urls_for
```
to
```python
from sneaky_claude.annas import looks_like_html, resolve_out_path, _gateway_urls_for
```

- [ ] **Step 5: Update `pyproject.toml`** — add the dep and the two scripts

Add `"selectolax>=0.3.25"` to `dependencies` (place after `"markdownify>=1.2.3",`):
```toml
    "markdownify>=1.2.3",
    "selectolax>=0.3.25",
```

Replace the `[project.scripts]` block:
```toml
[project.scripts]
sneaky-fetch = "sneaky_claude.cli:run"
scihub-fetch = "sneaky_claude.scihub:main"
annas-archive-fetch = "sneaky_claude.annas:main"
```

- [ ] **Step 6: Sync and run the full test suite**

Run: `cd /home/russ/Devel/sneaky-claude && uv sync && uv run pytest -q`
Expected: PASS — the existing sneaky-claude tests plus the 3 merged test files (≈19 new + existing), no errors.

- [ ] **Step 7: Smoke-test the new entry points resolve (offline)**

Run: `uv run annas-archive-fetch --help && uv run scihub-fetch --help && uv run sneaky-fetch --help`
Expected: all three print usage and exit 0.

- [ ] **Step 8: Commit**

```bash
git add src/sneaky_claude/_browser.py src/sneaky_claude/annas.py src/sneaky_claude/scihub.py \
        tests/test_urls.py tests/test_parsers.py tests/test_helpers.py tests/fixtures pyproject.toml uv.lock
git commit -m "feat: merge scihub/annas CLIs into sneaky_claude package"
```

---

### Task 2: Extract the shared `_download.py`

**Files:**
- Create: `src/sneaky_claude/_download.py`
- Modify: `src/sneaky_claude/annas.py`
- Modify: `tests/test_helpers.py`, `tests/test_urls.py`

**Interfaces:**
- Produces: `sneaky_claude._download` with `looks_like_html(content_type, head) -> bool`, `resolve_out_path(out, filename) -> Path`, `derive_filename(url, fallback_stem, extension=None) -> str`, `async download_first_working(urls, out, *, timeout, fallback_stem, extension=None, filename=None) -> Path | None`.
- `annas.py` now imports these instead of defining `looks_like_html`, `resolve_out_path`, `derive_filename`, `gateway_download`.

- [ ] **Step 1: Point the moved tests at `_download` (RED)**

In `tests/test_helpers.py`, change the import to split sources:
```python
from pathlib import Path
from sneaky_claude._download import looks_like_html, resolve_out_path
from sneaky_claude.annas import _gateway_urls_for
```

In `tests/test_urls.py`, the `derive_filename` symbol now comes from `_download`. Change the import line to:
```python
from sneaky_claude.annas import build_search_url, DEFAULT_BASE, md5_from_arg
from sneaky_claude._download import derive_filename
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_helpers.py tests/test_urls.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'sneaky_claude._download'`.

- [ ] **Step 3: Create `src/sneaky_claude/_download.py`**

```python
"""Shared atomic file downloader used by the annas and scihub CLIs."""

import os
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

import httpx


def looks_like_html(content_type, head: bytes) -> bool:
    """True if the response is an HTML page (a blocked/landing page, not a file)."""
    if content_type and "text/html" in content_type.lower():
        return True
    prefix = head[:512].lstrip().lower()
    return (
        prefix.startswith(b"<!doctype")
        or prefix.startswith(b"<html")
        or b"<head" in prefix[:200]
    )


def resolve_out_path(out, filename: str) -> Path:
    """Resolve --out (dir or explicit file) + a derived filename to a target path."""
    if out is None:
        return Path.cwd() / filename
    p = Path(out)
    if p.is_dir() or str(out).endswith("/") or p.suffix == "":
        return p / filename
    return p


def derive_filename(url: str, fallback_stem: str, extension: str | None = None) -> str:
    """Pick a filename: ?filename= param, else the URL's last path segment, else fallback_stem[.ext]."""
    parsed = urlparse(url)
    name = parse_qs(parsed.query).get("filename", [None])[0]
    if name:
        return os.path.basename(name)
    seg = os.path.basename(unquote(parsed.path))
    if seg and "." in seg:
        return seg
    return f"{fallback_stem}.{extension}" if extension else fallback_stem


async def download_first_working(urls, out, *, timeout, fallback_stem, extension=None, filename=None):
    """Try each URL in order; save the first non-HTML 200/206 response atomically.

    `filename` overrides derivation when given; otherwise derive_filename is used.
    Returns the saved Path, or None if every URL fails.
    """
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
        for url in urls:
            tmp = None
            try:
                async with client.stream("GET", url) as resp:
                    if resp.status_code not in (200, 206):
                        continue
                    ctype = resp.headers.get("content-type", "")
                    chunks = resp.aiter_bytes()
                    try:
                        first = await chunks.__anext__()
                    except StopAsyncIteration:
                        first = b""
                    if looks_like_html(ctype, first):
                        continue
                    name = filename or derive_filename(url, fallback_stem, extension)
                    path = resolve_out_path(out, name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = path.with_suffix(path.suffix + ".part")
                    with open(tmp, "wb") as f:
                        f.write(first)
                        async for chunk in chunks:
                            f.write(chunk)
                    os.replace(tmp, path)
                    return path
            except (httpx.HTTPError, OSError) as e:
                print(f"skip {url}: {e}", file=sys.stderr)
                if tmp is not None:
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
                continue
    return None
```

- [ ] **Step 4: Remove the moved definitions from `annas.py` and import them**

In `src/sneaky_claude/annas.py`, replace the top import block:
```python
import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, quote_plus, urlparse, parse_qs, unquote

import httpx
from selectolax.parser import HTMLParser

from ._browser import browser_session, fetch_html
```
with:
```python
import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, quote_plus

from selectolax.parser import HTMLParser

from ._browser import browser_session, fetch_html
from ._download import resolve_out_path, derive_filename, download_first_working
```

Delete these four function definitions from `annas.py` (now in `_download.py`): `looks_like_html`, `resolve_out_path`, `derive_filename`, and `gateway_download` (the whole `async def gateway_download(...)` block).

- [ ] **Step 5: Update the two `gateway_download` call sites in `run_download`**

In `src/sneaky_claude/annas.py`, the IPFS gateway fallback:
```python
        path = await gateway_download(
            gw_urls, out, timeout=timeout, cid=cids[0] if cids else md5, extension=extension
        )
```
becomes:
```python
        path = await download_first_working(
            gw_urls, out, timeout=timeout, fallback_stem=cids[0] if cids else md5, extension=extension
        )
```

And the slow-partner fallback:
```python
            path = await gateway_download([direct], out, timeout=timeout, cid=md5, extension=extension)
```
becomes:
```python
            path = await download_first_working([direct], out, timeout=timeout, fallback_stem=md5, extension=extension)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest -q`
Expected: PASS (all tests, including the re-pointed helper/url tests).

- [ ] **Step 7: Commit**

```bash
git add src/sneaky_claude/_download.py src/sneaky_claude/annas.py tests/test_helpers.py tests/test_urls.py
git commit -m "refactor: extract shared _download.py used by annas (and soon scihub)"
```

---

### Task 3: `scihub-fetch` downloads the PDF

**Files:**
- Modify: `src/sneaky_claude/scihub.py`
- Create: `tests/test_scihub.py`

**Interfaces:**
- Consumes: `download_first_working` from `sneaky_claude._download` (Task 2).
- Produces: `sneaky_claude.scihub._normalize_doi(doi) -> str`, `._doi_to_filename(doi) -> str`, updated `main()` that downloads the PDF to `--out` and prints the saved path.

- [ ] **Step 1: Write the failing tests** — `tests/test_scihub.py`

```python
from sneaky_claude.scihub import _normalize_doi, _doi_to_filename


def test_normalize_doi_strips_doi_org():
    assert _normalize_doi("https://doi.org/10.1016/j.x") == "10.1016/j.x"
    assert _normalize_doi("http://dx.doi.org/10.1016/j.x/") == "10.1016/j.x"
    assert _normalize_doi("  10.1016/j.x  ") == "10.1016/j.x"


def test_doi_to_filename():
    assert _doi_to_filename("10.1016/j.msea.2020.139860") == "10.1016_j.msea.2020.139860.pdf"
    assert _doi_to_filename("https://doi.org/10.1016/j.x") == "10.1016_j.x.pdf"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_scihub.py -q`
Expected: FAIL — `ImportError: cannot import name '_normalize_doi'`.

- [ ] **Step 3: Rewrite `scihub.py`** to normalize the DOI, resolve, and download

Replace the entire contents of `src/sneaky_claude/scihub.py` with:
```python
#!/usr/bin/env python3
"""Download a paper PDF from Sci-Hub by DOI (drives zendriver, then httpx)."""

import argparse
import asyncio
import re
import sys
from urllib.parse import urljoin

import zendriver as zd

from ._download import download_first_working

BASE = "https://sci-hub.mobi/en/"


def _normalize_doi(doi: str) -> str:
    """Strip a doi.org/dx.doi.org prefix and surrounding slashes/whitespace."""
    d = doi.strip()
    if "doi.org/" in d:
        d = d.split("doi.org/", 1)[1]
    return d.strip().rstrip("/")


def _doi_to_filename(doi: str) -> str:
    """Sanitize a DOI into a .pdf filename (unsafe chars → underscore)."""
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", _normalize_doi(doi))
    return f"{stem}.pdf"


async def resolve(doi: str, *, base: str = BASE, headless: bool = True) -> "str | None":
    """Load the Sci-Hub page for `doi` and return the embedded PDF (iframe) URL."""
    url = urljoin(base, doi)
    browser = await zd.start(headless=headless)
    try:
        page = await browser.get(url)
        iframe = None
        try:
            iframe = await page.select('iframe[title="PDF Viewer"]', timeout=20)
        except asyncio.TimeoutError:
            iframe = None
        if not iframe:
            iframes = await page.select_all("iframe", timeout=5)
            for candidate in iframes:
                cand_src = candidate.attrs.get("src", "")
                if ".pdf" in cand_src.lower() or candidate.attrs.get("title") == "PDF Viewer":
                    iframe = candidate
                    break
        if not iframe:
            return None
        src = iframe.attrs.get("src") or iframe.attrs.get("original-url")
        if not src:
            return None
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            src = urljoin(url, src)
        return src
    finally:
        await browser.stop()


async def _fetch_pdf(doi, out, *, base, timeout, headless):
    pdf_url = await resolve(doi, base=base, headless=headless)
    if not pdf_url:
        return None, None
    path = await download_first_working(
        [pdf_url], out, timeout=timeout,
        fallback_stem=doi.replace("/", "_"), extension="pdf",
        filename=_doi_to_filename(doi),
    )
    return pdf_url, path


def main() -> int:
    parser = argparse.ArgumentParser(description="Download a paper PDF from Sci-Hub by DOI.")
    parser.add_argument("doi", help="DOI, e.g. 10.1016/j.msea.2020.139860")
    parser.add_argument("--out", default=None, help="Output directory or file path")
    parser.add_argument("--timeout", type=int, default=60, help="Download timeout (s)")
    parser.add_argument("--base", default=BASE, help="Sci-Hub base URL (with /en/)")
    parser.add_argument("--no-headless", action="store_true", help="Visible browser (debug)")
    args = parser.parse_args()

    doi = _normalize_doi(args.doi)
    pdf_url, path = asyncio.run(
        _fetch_pdf(doi, args.out, base=args.base, timeout=args.timeout, headless=not args.no_headless)
    )
    if not pdf_url:
        print(f"Sci-Hub has no PDF for DOI: {doi}", file=sys.stderr)
        return 1
    if not path:
        print(f"Failed to download PDF for DOI: {doi} ({pdf_url})", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run unit tests to verify they pass**

Run: `uv run pytest tests/test_scihub.py -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Live smoke — download a real PDF by DOI**

Run:
```bash
rm -rf /tmp/scihub-smoke && uv run scihub-fetch 10.1016/j.msea.2020.139860 --out /tmp/scihub-smoke --timeout 90
/bin/ls -la /tmp/scihub-smoke && file /tmp/scihub-smoke/* | head -1
```
Expected: prints a saved path like `/tmp/scihub-smoke/10.1016_j.msea.2020.139860.pdf`; the file is a valid PDF. Sci-Hub can be flaky — retry once (or with `--no-headless`) if it fails transiently. If Sci-Hub genuinely lacks the paper, note it and pick another known-available DOI.

- [ ] **Step 6: Run the full suite**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/sneaky_claude/scihub.py tests/test_scihub.py
git commit -m "feat(scihub): download the PDF to --out (was: print URL)"
```

---

### Task 4: Marketplace + two plugin manifests + move skill/hook

**Files:**
- Create: `.claude-plugin/marketplace.json`
- Create: `plugins/sneaky-fetch/.claude-plugin/plugin.json`, `plugins/sneaky-fetch/hooks/hooks.json`
- Create: `plugins/sneaky-tools/.claude-plugin/plugin.json`
- Move: `claude/skills/sneaky-fetch/` → `plugins/sneaky-fetch/skills/sneaky-fetch/`; `claude/hooks/block-webfetch.sh` → `plugins/sneaky-fetch/hooks/block-webfetch.sh`

- [ ] **Step 1: Create the plugin directory skeleton**

```bash
cd /home/russ/Devel/sneaky-claude
mkdir -p .claude-plugin plugins/sneaky-fetch/.claude-plugin plugins/sneaky-fetch/hooks \
         plugins/sneaky-fetch/skills plugins/sneaky-tools/.claude-plugin plugins/sneaky-tools/skills
```

- [ ] **Step 2: Move the existing skill and hook into the `sneaky-fetch` plugin**

```bash
git mv claude/skills/sneaky-fetch plugins/sneaky-fetch/skills/sneaky-fetch
git mv claude/hooks/block-webfetch.sh plugins/sneaky-fetch/hooks/block-webfetch.sh
```

- [ ] **Step 3: Write `.claude-plugin/marketplace.json`**

```json
{
  "name": "sneaky-claude",
  "owner": { "name": "Russ Webber", "email": "russ.webber@greenroomrobotics.com" },
  "plugins": [
    {
      "name": "sneaky-fetch",
      "source": "./plugins/sneaky-fetch",
      "description": "Bot-evading, JS-rendering WebFetch replacement (disables the built-in WebFetch)."
    },
    {
      "name": "sneaky-tools",
      "source": "./plugins/sneaky-tools",
      "description": "Skills for obtaining books and papers Claude can't get from open sources."
    }
  ]
}
```

- [ ] **Step 4: Write `plugins/sneaky-fetch/.claude-plugin/plugin.json`**

```json
{
  "name": "sneaky-fetch",
  "description": "Bot-evading, JS-rendering replacement for the built-in WebFetch tool.",
  "version": "0.1.0",
  "author": { "name": "Russ Webber", "email": "russ.webber@greenroomrobotics.com" },
  "license": "MIT",
  "hooks": "./hooks/hooks.json"
}
```

- [ ] **Step 5: Write `plugins/sneaky-fetch/hooks/hooks.json`**

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "WebFetch",
        "hooks": [
          {
            "type": "command",
            "command": "bash \"${CLAUDE_PLUGIN_ROOT}/hooks/block-webfetch.sh\""
          }
        ]
      }
    ]
  }
}
```

- [ ] **Step 6: Write `plugins/sneaky-tools/.claude-plugin/plugin.json`**

```json
{
  "name": "sneaky-tools",
  "description": "Retrieval skills: obtain books (Anna's Archive) and papers (Sci-Hub by DOI) Claude can't get from open sources.",
  "version": "0.1.0",
  "author": { "name": "Russ Webber", "email": "russ.webber@greenroomrobotics.com" },
  "license": "MIT"
}
```

- [ ] **Step 7: Validate all manifests parse and the layout is correct**

Run:
```bash
cd /home/russ/Devel/sneaky-claude
python3 -c "import json; [json.load(open(f)) for f in ['.claude-plugin/marketplace.json','plugins/sneaky-fetch/.claude-plugin/plugin.json','plugins/sneaky-fetch/hooks/hooks.json','plugins/sneaky-tools/.claude-plugin/plugin.json']]; print('all manifests valid')"
test -f plugins/sneaky-fetch/skills/sneaky-fetch/SKILL.md && test -x plugins/sneaky-fetch/hooks/block-webfetch.sh && echo "skill+hook in place"
```
Expected: `all manifests valid` and `skill+hook in place`.

(Manual, post-merge: `/plugin marketplace add ./` then `/plugin install …@sneaky-claude` to confirm loading — documented in the README; not runnable headless here.)

- [ ] **Step 8: Commit**

```bash
git add .claude-plugin plugins
git commit -m "feat: marketplace + sneaky-fetch/sneaky-tools plugins; move skill+hook into plugin"
```

---

### Task 5: `obtaining-books` (relocate + edit) and new `obtaining-papers` skill

**Files:**
- Create: `plugins/sneaky-tools/skills/obtaining-books/SKILL.md` (from the personal skill, edited)
- Create: `plugins/sneaky-tools/skills/obtaining-papers/SKILL.md` (new)

- [ ] **Step 1: Copy the current `obtaining-books` skill into the plugin**

```bash
cd /home/russ/Devel/sneaky-claude
mkdir -p plugins/sneaky-tools/skills/obtaining-books
cp "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/obtaining-books/SKILL.md" \
   plugins/sneaky-tools/skills/obtaining-books/SKILL.md
```

- [ ] **Step 2: Edit the prerequisite line** in `plugins/sneaky-tools/skills/obtaining-books/SKILL.md`

Change:
```bash
command -v annas-archive-fetch || uv tool install --force /home/russ/Devel/sneaky-search
```
to:
```bash
command -v annas-archive-fetch || uv tool install --from "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/marketplaces/sneaky-claude" sneaky-claude
```

- [ ] **Step 3: Replace the "Papers by DOI" section with a pointer to `obtaining-papers`**

Change this block:
```markdown
## Papers by DOI

```bash
scihub-fetch 10.1016/j.msea.2020.139860   # prints the PDF URL to stdout
```
```
to:
```markdown
## Papers

For a journal or conference **paper**, use the `obtaining-papers` skill instead
(resolve the paper to a DOI, then `scihub-fetch <DOI> --out …` downloads the PDF).
```

- [ ] **Step 4: Fix the Quick Reference row for papers**

Change:
```markdown
| Paper PDF from a DOI | `scihub-fetch <DOI>` |
```
to:
```markdown
| A paper instead of a book | use the `obtaining-papers` skill |
```

- [ ] **Step 5: Create `plugins/sneaky-tools/skills/obtaining-papers/SKILL.md`**

```markdown
---
name: obtaining-papers
description: Use when you need the full text (PDF) of a specific journal or conference paper that isn't freely available (not on arXiv, PubMed Central, a preprint server, or the publisher's open-access page). Triggers: paper not found, paywalled paper, journal article PDF, "get me this paper", need full text of a citation, DOI download, Sci-Hub.
---

# Obtaining Papers

## Overview

Fetch a paywalled paper's PDF with the local `scihub-fetch` command. **A paper must
first be resolved to its DOI**; `scihub-fetch <DOI>` then downloads the PDF to disk.

**Core principle:** exhaust open/legal sources first (arXiv, PubMed Central, the
publisher's OA page, the author's site). Only then resolve the DOI and use
`scihub-fetch`. Do not hand-crawl publisher or mirror pages.

## When to Use

- You need the actual PDF of a specific paper and it isn't freely/legally available.
- You have, or can look up, the paper's DOI.

**When NOT to use:**
- The PDF is freely available (arXiv / PMC / publisher OA) → use that.
- You only need the abstract or a citation → get it from the metadata.
- It's a book, not a paper → use the `obtaining-books` skill.

## Prerequisites

    command -v scihub-fetch || uv tool install --from "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/marketplaces/sneaky-claude" sneaky-claude

## Workflow

1. **Confirm** the paper isn't freely available and isn't already on disk.
2. **Resolve the DOI.** If you don't already have it:
   - Look it up from the citation via Crossref:
     `curl -s "https://api.crossref.org/works?query.bibliographic=<title + authors + year>&rows=1"`
     and read `message.items[0].DOI`.
   - Or WebSearch the title plus "doi".
   - No DOI (e.g. a book, report, or thesis)? Use the `obtaining-books` skill instead.
3. **Download the PDF:**

        scihub-fetch <DOI> --out ./downloads
        # e.g. scihub-fetch 10.1016/j.msea.2020.139860 --out ./downloads
        # --timeout 60 (default), --no-headless (debug)

   Prints the saved PDF path (named from the DOI). Read that path for the contents.
4. If Sci-Hub doesn't have it, `scihub-fetch` exits non-zero — note that and stop
   (don't crawl mirror sites).

## Quick Reference

| Need | Command |
|------|---------|
| Download a paper by DOI | `scihub-fetch <DOI> --out DIR` |
| Look up a DOI from a citation | `curl -s "https://api.crossref.org/works?query.bibliographic=...&rows=1"` |
| A book instead of a paper | use the `obtaining-books` skill |
| All flags | `scihub-fetch --help` |

## Common Mistakes

- **Skipping the DOI step.** `scihub-fetch` takes a DOI, not a title or URL — resolve it first.
- **Crawling publisher/mirror pages by hand.** Use `scihub-fetch`; if it fails, stop.
- **Using it for open-access papers.** Check arXiv/PMC/OA first.
- **Trying it on books.** Use `obtaining-books` (Anna's Archive) for books.
```

- [ ] **Step 6: Verify both skills have valid frontmatter**

Run:
```bash
cd /home/russ/Devel/sneaky-claude
for f in plugins/sneaky-tools/skills/*/SKILL.md; do
  head -1 "$f" | grep -q '^---$' && grep -q '^name:' "$f" && grep -q '^description:' "$f" \
    && echo "OK $f" || echo "BAD $f"
done
grep -q "obtaining-papers" plugins/sneaky-tools/skills/obtaining-books/SKILL.md && echo "books points to papers"
grep -q "prints the PDF URL" plugins/sneaky-tools/skills/obtaining-books/SKILL.md && echo "STALE papers text still present" || echo "stale papers text removed"
```
Expected: `OK …/obtaining-books/SKILL.md`, `OK …/obtaining-papers/SKILL.md`, `books points to papers`, `stale papers text removed`.

- [ ] **Step 7: Commit**

```bash
git add plugins/sneaky-tools/skills
git commit -m "feat(skills): relocate obtaining-books, add obtaining-papers to sneaky-tools plugin"
```

---

### Task 6: Delete scripts, rewrite README, migrate, finalize

**Files:**
- Delete: `install.sh`, `claude/settings.snippet.json` (and the now-empty `claude/` tree)
- Modify: `README.md`

- [ ] **Step 1: Delete the install script and settings snippet**

```bash
cd /home/russ/Devel/sneaky-claude
git rm install.sh claude/settings.snippet.json
# claude/ should now be empty (skill+hook were moved in Task 4); remove if present
rmdir claude/skills claude/hooks claude 2>/dev/null || true
git status --short
```
Expected: `install.sh` and `claude/settings.snippet.json` staged for deletion; no leftover tracked files under `claude/`.

- [ ] **Step 2: Rewrite `README.md`**

Replace the entire contents of `README.md` with:
```markdown
# sneaky-claude

Bot-evading, JavaScript-rendering retrieval tools and Claude Code skills for
content Claude otherwise can't get: **web pages** (a WebFetch replacement),
**books**, and **papers**.

## What's in here

Three CLIs (one `uv` package) and a Claude Code **plugin marketplace** with two plugins.

**CLIs**
- `sneaky-fetch <url>` — render a page in undetected Chromium and return Markdown
  (a drop-in replacement for the built-in WebFetch).
- `annas-archive-fetch search|download` — find and download books from Anna's
  Archive (IPFS via kubo/gateways, with a no-waitlist slow-partner fallback).
- `scihub-fetch <DOI>` — download a paper's PDF from Sci-Hub by DOI.

**Plugins** (in the `sneaky-claude` marketplace)
- `sneaky-fetch` — the `sneaky-fetch` skill **plus a hook that disables the built-in
  WebFetch** and redirects Claude to `sneaky-fetch`. Installing this is a global change
  (see warning below).
- `sneaky-tools` — the `obtaining-books` and `obtaining-papers` skills. No hook; installing
  it changes nothing about WebFetch.

## Install

Install the CLIs on your PATH:

```bash
uv tool install --from . sneaky-claude          # from a local clone
# or, once published:  uv tool install git+<repo-url>
```

Add the marketplace and install whichever plugins you want:

```bash
/plugin marketplace add .                        # local clone; or: /plugin marketplace add <repo-url>
/plugin install sneaky-tools@sneaky-claude       # book/paper skills — safe, no WebFetch change
/plugin install sneaky-fetch@sneaky-claude       # WebFetch replacement — DISABLES the built-in WebFetch
```

The skills also self-bootstrap the CLIs on first use
(`command -v … || uv tool install …`), so the explicit `uv tool install` is optional.

### ⚠️ Installing the `sneaky-fetch` plugin is a global change

The `sneaky-fetch` plugin ships a `PreToolUse` hook that denies the `WebFetch`
tool in **every** Claude Code session while the plugin is enabled. `WebSearch` is
untouched. To undo it, disable/uninstall the `sneaky-fetch` plugin. The
`sneaky-tools` plugin has no hook and does not affect WebFetch.

## Usage

```bash
sneaky-fetch <url> [--full|--raw|--screenshot|--json] [--timeout 60] [--proxy socks5://…]
annas-archive-fetch search "TITLE AUTHOR" [--ext pdf] [--max-results 20]
annas-archive-fetch download <md5> --out ./downloads [--no-slow] [--list]
scihub-fetch <DOI> --out ./downloads [--timeout 60]
```

Run any command with `--help` for the full flag list.

## Requirements

- Python 3.12 (pinned via `.python-version`).
- A system Chromium/Chrome (`sneaky-fetch` autodetects; override with `SNEAKY_BROWSER_PATH`).
- For `annas-archive-fetch` downloads: the `ipfs` (kubo) binary is used when present
  (its daemon is auto-started); otherwise public IPFS gateways / slow-partner servers are used.

## Development

```bash
uv sync
uv run pytest -q
SNEAKY_LIVE_TESTS=1 uv run pytest tests/test_live_smoke.py -v   # opt-in live smoke
```

## Out of scope

LLM summarization, response caching, DOI-resolver tooling, membership "fast partner"
downloads, and non-IPFS/waitlisted Anna's mirrors are intentionally not implemented.
```

- [ ] **Step 3: Migrate the environment** — replace the old tool, remove the personal skill

```bash
uv tool uninstall sneaky-search 2>/dev/null || true
cd /home/russ/Devel/sneaky-claude && uv tool install --from . sneaky-claude --force
rm -rf "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/obtaining-books"
```

- [ ] **Step 4: Finalize verification**

Run:
```bash
cd /home/russ/Devel/sneaky-claude
uv run pytest -q
command -v sneaky-fetch scihub-fetch annas-archive-fetch
uv run scihub-fetch --help >/dev/null && uv run annas-archive-fetch --help >/dev/null && echo "all CLIs OK"
```
Expected: tests PASS; all three commands resolve on PATH; `all CLIs OK`.

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: rewrite README for the plugin pack; remove install.sh + settings snippet"
```

---

## Self-Review

**Spec coverage:**
- Merge both CLIs into `sneaky_claude` + scripts + selectolax dep → Task 1. ✓
- Shared `_download.py` (looks_like_html, resolve_out_path, derive_filename, download_first_working w/ filename override) used by annas → Task 2; used by scihub → Task 3. ✓
- `scihub-fetch` downloads the PDF to `--out`, DOI-named, prints path → Task 3. ✓
- Two plugins in one marketplace; WebFetch hook only in `sneaky-fetch`; hook via `hooks.json` + `${CLAUDE_PLUGIN_ROOT}` → Task 4. ✓
- `obtaining-books` relocated + prereq/paper edits; new `obtaining-papers` (DOI-first) → Task 5. ✓
- No install scripts (delete `install.sh` + `settings.snippet.json`); README rewrite; migration (uninstall old tool, remove personal skill) → Task 6. ✓
- Tests merged with rewritten imports + fixtures; live smokes for annas/scihub; plugin manifest validation → Tasks 1/2/3/4. ✓

**Placeholder scan:** No TBD/TODO; every code/edit step shows exact content or exact old→new strings; move steps use concrete `cp`/`git mv` with real paths. ✓

**Type consistency:** `download_first_working(urls, out, *, timeout, fallback_stem, extension=None, filename=None)` defined in Task 2 and called with those kwargs in Task 2 (annas) and Task 3 (scihub). `derive_filename(url, fallback_stem, extension=None)` — annas' internal positional calls remain valid (only the param name changed). `_normalize_doi`/`_doi_to_filename` defined and tested in Task 3. Test imports point at `sneaky_claude._download` (helpers) and `sneaky_claude.annas` (`_gateway_urls_for`, parsers). ✓

**Note:** Task 4's plugin-load and Task 3's Sci-Hub download are network/interactive; both have explicit verification steps and retry guidance. The `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/marketplaces/sneaky-claude` self-bootstrap path assumes marketplace name `sneaky-claude` (it is) and the standard clone location.
```
