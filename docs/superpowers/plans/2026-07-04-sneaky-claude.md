# sneaky-claude Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a `uv`-managed Python tool `sneaky-fetch` that renders pages in real Chromium (via zendriver, undetected) and returns WebFetch-shaped Markdown, plus global Claude config that blocks the built-in WebFetch and redirects to it.

**Architecture:** A `sniff → route → convert` pipeline. An `httpx` header-sniff decides routing: `text/html` (or empty content-type) is rendered in Chromium via zendriver then converted to Markdown; binary content-types are downloaded directly and persisted to a temp file (WebFetch-style path note); other text is passed through. Conversion defaults to trafilatura main-content extraction, with a `--full` flag for whole-page markdownify (WebFetch parity). Global `~/.claude` hook + skill enforce use over WebFetch.

**Tech Stack:** Python 3.12, uv, zendriver (CDP browser automation), httpx (header sniff + binary download), trafilatura (main-content → Markdown), markdownify + beautifulsoup4 (whole-page → Markdown), pytest.

## Global Constraints

- **Python:** 3.12, pinned via `uv python pin 3.12` (avoid 3.14 lxml/zendriver breakage).
- **Runtime dependencies:** `zendriver`, `httpx`, `trafilatura`, `markdownify` only (beautifulsoup4 arrives transitively via markdownify). Dev: `pytest`.
- **Output cap:** Markdown truncated at exactly `1048576` bytes with an appended truncation marker (WebFetch parity).
- **Binary note format:** `Binary content (<content-type>, <human-size>) saved to <path>`.
- **Browser:** system Chromium; resolve `SNEAKY_BROWSER_PATH` env first, else first existing of `/usr/bin/chromium`, `/usr/bin/chromium-browser`, `/usr/bin/google-chrome`.
- **HTTP:** upgrade `http://` → `https://` before fetching (WebFetch parity).
- **Install scope:** global `~/.claude` (hook + skill); `sneaky-fetch` on PATH via `uv tool install`.
- **`is_binary` predicate (mirror WebFetch `Hbo`):** empty/None → not binary; strip `;`-params and lowercase; `text/*` → not binary; `application/json` or `*+json` → not binary; `application/xml` or `*+xml` → not binary; `application/javascript*` → not binary; `application/x-www-form-urlencoded` → not binary; everything else → binary.

---

### Task 1: Project scaffold + dependency & API verification

Establishes the uv project, pins Python, installs deps, and **verifies the exact zendriver and trafilatura API surface** against the installed versions (recorded in `docs/API_NOTES.md`) so later tasks use correct signatures. This is the one task allowed to touch the network.

**Files:**
- Create: `pyproject.toml`, `.python-version`, `src/sneaky_claude/__init__.py`, `docs/API_NOTES.md`, `scratch/verify_api.py`

**Interfaces:**
- Produces: an installed, importable environment (`zendriver`, `httpx`, `trafilatura`, `markdownify`), the `src/sneaky_claude` package, and confirmed API notes consumed by Tasks 3 & 4.

- [ ] **Step 1: Pin Python and create the uv project**

```bash
cd ~/Devel/sneaky-claude
uv init --lib --name sneaky-claude --python 3.12 .
uv python pin 3.12
```
Expected: creates `pyproject.toml`, `.python-version` (contents `3.12`), and `src/sneaky_claude/__init__.py`. If `src/` layout differs, move package code under `src/sneaky_claude/`.

- [ ] **Step 2: Add dependencies**

```bash
uv add zendriver httpx trafilatura markdownify
uv add --dev pytest
```
Expected: dependencies appear under `[project.dependencies]`; `uv.lock` written; a `.venv` is created.

- [ ] **Step 3: Verify imports resolve**

Run: `uv run python -c "import zendriver, httpx, trafilatura, markdownify, bs4; print('ok')"`
Expected: prints `ok`. If `bs4` is missing, run `uv add beautifulsoup4`.

- [ ] **Step 4: Write an API-verification scratch script**

Create `scratch/verify_api.py`:
```python
"""Confirm the exact third-party API used by later tasks. Network-touching; run once."""
import asyncio, inspect
import trafilatura, zendriver as zd
from markdownify import markdownify

def check_trafilatura():
    html = "<html><body><article><h1>Hi</h1><p>Body text here.</p></article></body></html>"
    md = trafilatura.extract(html, output_format="markdown")
    print("trafilatura.extract(output_format='markdown') ->", repr(md))
    print("markdownify ->", repr(markdownify(html, heading_style="ATX")))

async def check_zendriver():
    browser = await zd.start(headless=True)
    try:
        page = await browser.get("https://example.com")
        await page.sleep(1)
        html = await page.get_content()
        title = await page.evaluate("document.title")
        href = await page.evaluate("location.href")
        print("get_content len:", len(html), "| title:", title, "| href:", href)
    finally:
        await browser.stop()

if __name__ == "__main__":
    check_trafilatura()
    asyncio.run(check_zendriver())
```

- [ ] **Step 5: Run it and record findings**

Run: `uv run python scratch/verify_api.py`
Expected: trafilatura prints Markdown containing `# Hi` and the body; zendriver prints a non-zero HTML length, title `Example Domain`, and the href.
Record the confirmed call signatures (and any deltas — e.g. if `output_format` must be a different kwarg, or `save_screenshot`/`get_content`/`evaluate` differ) in `docs/API_NOTES.md`. **Tasks 3 and 4 must use the signatures recorded here.**

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "chore: scaffold uv project, pin py3.12, verify zendriver/trafilatura API"
```

---

### Task 2: binary.py — content-type routing and persistence

**Files:**
- Create: `src/sneaky_claude/binary.py`, `tests/test_binary.py`

**Interfaces:**
- Produces:
  - `is_binary(content_type: str | None) -> bool`
  - `ext_for(content_type: str | None) -> str`  (file extension without dot; `"bin"` fallback)
  - `human_size(n: int) -> str`  (e.g. `"48.2 KB"`)
  - `persist(data: bytes, content_type: str | None, dest_dir: pathlib.Path) -> pathlib.Path`
  - `binary_note(path: pathlib.Path, content_type: str | None, size: int) -> str`
- Consumed by: Task 4 (`fetch.py`).

- [ ] **Step 1: Write failing tests**

Create `tests/test_binary.py`:
```python
from pathlib import Path
from sneaky_claude import binary

def test_is_binary_text_and_structured_are_not_binary():
    for ct in ["text/html", "text/plain; charset=utf-8", "application/json",
               "application/ld+json", "application/xml", "image/svg+xml",
               "application/javascript", "application/x-www-form-urlencoded", "", None]:
        assert binary.is_binary(ct) is False, ct

def test_is_binary_true_for_media():
    for ct in ["image/png", "image/jpeg", "application/pdf", "font/woff2",
               "application/octet-stream"]:
        assert binary.is_binary(ct) is True, ct

def test_ext_for_known_and_unknown():
    assert binary.ext_for("image/png") == "png"
    assert binary.ext_for("image/jpeg") == "jpg"
    assert binary.ext_for("application/pdf") == "pdf"
    assert binary.ext_for("application/octet-stream") == "bin"

def test_human_size():
    assert binary.human_size(512) == "512 B"
    assert binary.human_size(49408) == "48.2 KB"

def test_persist_and_note(tmp_path: Path):
    p = binary.persist(b"\x89PNG\r\n", "image/png", tmp_path)
    assert p.exists() and p.suffix == ".png"
    assert p.read_bytes() == b"\x89PNG\r\n"
    note = binary.binary_note(p, "image/png", 6)
    assert note == f"Binary content (image/png, 6 B) saved to {p}"
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_binary.py -v`
Expected: FAIL — `ModuleNotFoundError` / `AttributeError` (module not written).

- [ ] **Step 3: Implement `binary.py`**

Create `src/sneaky_claude/binary.py`:
```python
from __future__ import annotations
import secrets
from pathlib import Path

_EXT = {
    "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
    "image/webp": "webp", "application/pdf": "pdf",
}

def _base(content_type: str | None) -> str:
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()

def is_binary(content_type: str | None) -> bool:
    ct = _base(content_type)
    if not ct:
        return False
    if ct.startswith("text/"):
        return False
    if ct == "application/json" or ct.endswith("+json"):
        return False
    if ct == "application/xml" or ct.endswith("+xml"):
        return False
    if ct.startswith("application/javascript"):
        return False
    if ct == "application/x-www-form-urlencoded":
        return False
    return True

def ext_for(content_type: str | None) -> str:
    return _EXT.get(_base(content_type), "bin")

def human_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"

def persist(data: bytes, content_type: str | None, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = f"sneakyfetch-{secrets.token_hex(4)}.{ext_for(content_type)}"
    path = dest_dir / name
    path.write_bytes(data)
    return path

def binary_note(path: Path, content_type: str | None, size: int) -> str:
    ct = _base(content_type) or "unknown type"
    return f"Binary content ({ct}, {human_size(size)}) saved to {path}"
```

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run pytest tests/test_binary.py -v`
Expected: PASS (all 5 tests).

- [ ] **Step 5: Commit**

```bash
git add src/sneaky_claude/binary.py tests/test_binary.py
git commit -m "feat: content-type routing and binary persistence"
```

---

### Task 3: extract.py — HTML → Markdown

**Files:**
- Create: `src/sneaky_claude/extract.py`, `tests/test_extract.py`, `tests/fixtures/article.html`, `tests/fixtures/noisy.html`

**Interfaces:**
- Consumes: trafilatura/markdownify signatures confirmed in `docs/API_NOTES.md` (Task 1).
- Produces: `to_markdown(html: str, *, full: bool = False) -> tuple[str, bool]` returning `(markdown, truncated)`.
- Consumed by: Task 4 (`fetch.py`).

- [ ] **Step 1: Create fixtures**

Create `tests/fixtures/article.html`:
```html
<html><head><title>Doc</title></head><body>
<nav>Home About Contact</nav>
<article><h1>Main Title</h1><p>The important paragraph of content.</p></article>
<footer>Copyright 2026</footer>
</body></html>
```
Create `tests/fixtures/noisy.html`:
```html
<html><body>
<script>var x = 1;</script><style>.a{color:red}</style>
<noscript>enable js</noscript><iframe src="ad.html"></iframe>
<h1>Kept Heading</h1><p>Kept paragraph.</p>
</body></html>
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_extract.py`:
```python
from pathlib import Path
from sneaky_claude.extract import to_markdown

FIX = Path(__file__).parent / "fixtures"

def test_default_extracts_main_content_dropping_boilerplate():
    md, truncated = to_markdown((FIX / "article.html").read_text())
    assert "Main Title" in md
    assert "important paragraph" in md
    assert "About Contact" not in md      # nav boilerplate dropped
    assert "Copyright 2026" not in md      # footer dropped
    assert truncated is False

def test_full_mode_strips_only_noise_elements():
    md, _ = to_markdown((FIX / "noisy.html").read_text(), full=True)
    assert "Kept Heading" in md
    assert "Kept paragraph." in md
    assert "var x = 1" not in md           # script stripped
    assert "color:red" not in md           # style stripped
    assert "enable js" not in md           # noscript stripped

def test_fallback_to_whole_page_when_extraction_empty():
    # A bare fragment trafilatura won't treat as an article still yields content.
    md, _ = to_markdown("<div><h2>Bare</h2><p>Fragment body.</p></div>")
    assert "Bare" in md and "Fragment body." in md

def test_truncation_marker_and_flag():
    big = "<html><body><article>" + "<p>word</p>" * 200000 + "</article></body></html>"
    md, truncated = to_markdown(big)
    assert truncated is True
    assert len(md.encode()) <= 1_048_576 + len("\n\n[content truncated]")
    assert md.endswith("[content truncated]")
```

- [ ] **Step 3: Run to verify failure**

Run: `uv run pytest tests/test_extract.py -v`
Expected: FAIL — module/function not defined.

- [ ] **Step 4: Implement `extract.py`**

Create `src/sneaky_claude/extract.py`:
```python
from __future__ import annotations
import trafilatura
from bs4 import BeautifulSoup
from markdownify import markdownify

CAP = 1_048_576
_MARK = "\n\n[content truncated]"
_NOISE = ["script", "style", "noscript", "iframe"]

def _whole_page(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_NOISE):
        tag.decompose()
    return markdownify(str(soup), heading_style="ATX").strip()

def _cap(md: str) -> tuple[str, bool]:
    if len(md.encode()) <= CAP:
        return md, False
    truncated = md.encode()[:CAP].decode("utf-8", "ignore")
    return truncated + _MARK, True

def to_markdown(html: str, *, full: bool = False) -> tuple[str, bool]:
    if full:
        return _cap(_whole_page(html))
    md = trafilatura.extract(html, output_format="markdown")
    if not md or not md.strip():
        md = _whole_page(html)
    return _cap(md)
```
Note: if `docs/API_NOTES.md` recorded a different trafilatura kwarg, use that exact call here.

- [ ] **Step 5: Run tests to verify pass**

Run: `uv run pytest tests/test_extract.py -v`
Expected: PASS (4 tests). If `test_default_...` fails because trafilatura keeps/drops differently, adjust the fixture assertions to the recorded real behavior — the contract is "main content kept, boilerplate dropped," not exact whitespace.

- [ ] **Step 6: Commit**

```bash
git add src/sneaky_claude/extract.py tests/test_extract.py tests/fixtures/
git commit -m "feat: HTML to Markdown with main-content extraction and --full mode"
```

---

### Task 4: fetch.py — sniff, render, orchestrate

**Files:**
- Create: `src/sneaky_claude/fetch.py`, `tests/test_fetch.py`

**Interfaces:**
- Consumes: `binary.is_binary/persist/binary_note` (Task 2); `extract.to_markdown` (Task 3); zendriver signatures from `docs/API_NOTES.md` (Task 1).
- Produces:
  - `@dataclass Result(final_url: str, title: str | None, status: int | None, content_type: str | None, body: str, truncated: bool, screenshot: str | None, is_binary: bool)`
  - `resolve_browser() -> str | None`
  - `upgrade(url: str) -> str`
  - `async def sniff(url: str, timeout: float) -> tuple[str | None, int | None, bytes | None]`  (content_type, status, body-if-not-html)
  - `async def render(url: str, timeout: float, *, screenshot: bool, dest_dir) -> tuple[str, str, str | None, str | None]`  (html, final_url, title, screenshot_path)
  - `async def fetch(url: str, *, full=False, screenshot=False, raw=False, timeout=30.0, dest_dir=None) -> Result`
- Consumed by: Task 5 (`cli.py`).

- [ ] **Step 1: Write failing tests (routing logic, no live browser)**

Create `tests/test_fetch.py`:
```python
import os
from pathlib import Path
import pytest
from sneaky_claude import fetch as F

def test_upgrade_http_to_https():
    assert F.upgrade("http://x.com/a") == "https://x.com/a"
    assert F.upgrade("https://x.com") == "https://x.com"

def test_resolve_browser_prefers_env(monkeypatch, tmp_path):
    fake = tmp_path / "chrome"; fake.write_text("")
    monkeypatch.setenv("SNEAKY_BROWSER_PATH", str(fake))
    assert F.resolve_browser() == str(fake)

@pytest.mark.asyncio
async def test_fetch_binary_persists_without_browser(monkeypatch, tmp_path):
    async def fake_sniff(url, timeout):
        return "image/png", 200, b"\x89PNG\r\ndata"
    monkeypatch.setattr(F, "sniff", fake_sniff)
    async def boom(*a, **k):  # render must NOT be called for binary
        raise AssertionError("render called for binary")
    monkeypatch.setattr(F, "render", boom)
    r = await F.fetch("https://x.com/i.png", dest_dir=tmp_path)
    assert r.is_binary is True
    assert "Binary content (image/png," in r.body
    assert "saved to" in r.body

@pytest.mark.asyncio
async def test_fetch_html_renders_and_converts(monkeypatch, tmp_path):
    async def fake_sniff(url, timeout):
        return "text/html; charset=utf-8", 200, None
    async def fake_render(url, timeout, *, screenshot, dest_dir):
        return ("<html><body><article><h1>T</h1><p>Hello body.</p></article></body></html>",
                "https://x.com/final", "T", None)
    monkeypatch.setattr(F, "sniff", fake_sniff)
    monkeypatch.setattr(F, "render", fake_render)
    r = await F.fetch("https://x.com", dest_dir=tmp_path)
    assert r.is_binary is False
    assert r.final_url == "https://x.com/final"
    assert "Hello body." in r.body
```
Add pytest-asyncio: `uv add --dev pytest-asyncio` and put `asyncio_mode = "auto"` under `[tool.pytest.ini_options]` in `pyproject.toml`.

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_fetch.py -v`
Expected: FAIL — module/attrs not defined.

- [ ] **Step 3: Implement `fetch.py`**

Create `src/sneaky_claude/fetch.py`:
```python
from __future__ import annotations
import asyncio, os, tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx
import zendriver as zd

from . import binary
from .extract import to_markdown

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
_CANDIDATES = ["/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"]

@dataclass
class Result:
    final_url: str
    title: str | None
    status: int | None
    content_type: str | None
    body: str
    truncated: bool
    screenshot: str | None
    is_binary: bool

def upgrade(url: str) -> str:
    return "https://" + url[len("http://"):] if url.startswith("http://") else url

def resolve_browser() -> str | None:
    env = os.environ.get("SNEAKY_BROWSER_PATH")
    if env and Path(env).exists():
        return env
    return next((c for c in _CANDIDATES if Path(c).exists()), None)

def _dest(dest_dir) -> Path:
    return Path(dest_dir) if dest_dir else Path(tempfile.gettempdir()) / "sneaky-claude"

async def sniff(url: str, timeout: float):
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout,
                                 headers={"User-Agent": UA}) as client:
        async with client.stream("GET", url) as resp:
            ct = resp.headers.get("content-type", "")
            need_body = bool(ct) and "text/html" not in ct.lower()
            body = await resp.aread() if need_body else None
            return ct or None, resp.status_code, body

async def render(url: str, timeout: float, *, screenshot: bool, dest_dir):
    browser = await zd.start(headless=True, browser_executable_path=resolve_browser())
    try:
        page = await asyncio.wait_for(browser.get(url), timeout=timeout)
        await page.sleep(2)
        html = await page.get_content()
        title = await page.evaluate("document.title")
        final_url = await page.evaluate("location.href")
        shot = None
        if screenshot:
            d = _dest(dest_dir); d.mkdir(parents=True, exist_ok=True)
            shot = str(d / "sneakyfetch-screenshot.png")
            await page.save_screenshot(shot, full_page=True)
        return html, final_url or url, title, shot
    finally:
        await browser.stop()

async def fetch(url: str, *, full=False, screenshot=False, raw=False,
                timeout: float = 30.0, dest_dir=None) -> Result:
    url = upgrade(url)
    ct, status, body = await sniff(url, timeout)
    if binary.is_binary(ct):
        data = body or b""
        path = binary.persist(data, ct, _dest(dest_dir))
        return Result(url, None, status, ct, binary.binary_note(path, ct, len(data)),
                      False, None, True)
    if ct and "text/html" not in ct.lower():           # non-HTML text: pass through
        text = (body or b"").decode("utf-8", "ignore")
        return Result(url, None, status, ct, text, False, None, False)
    html, final_url, title, shot = await render(url, timeout, screenshot=screenshot,
                                                dest_dir=dest_dir)
    if raw:
        return Result(final_url, title, status, ct, html, False, shot, False)
    md, truncated = to_markdown(html, full=full)
    return Result(final_url, title, status, ct, md, truncated, shot, False)
```
Note: adjust `browser.get`/`get_content`/`evaluate`/`save_screenshot` to the exact signatures in `docs/API_NOTES.md` if they differed.

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run pytest tests/test_fetch.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add src/sneaky_claude/fetch.py tests/test_fetch.py pyproject.toml
git commit -m "feat: fetch orchestration (sniff/route/render)"
```

---

### Task 5: cli.py — the `sneaky-fetch` command

**Files:**
- Create: `src/sneaky_claude/cli.py`, `tests/test_cli.py`
- Modify: `pyproject.toml` (add `[project.scripts]` entry point)

**Interfaces:**
- Consumes: `fetch.fetch`, `fetch.Result` (Task 4).
- Produces: `main(argv: list[str] | None = None) -> int`; console script `sneaky-fetch`.

- [ ] **Step 1: Add the entry point to `pyproject.toml`**

```toml
[project.scripts]
sneaky-fetch = "sneaky_claude.cli:run"
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_cli.py`:
```python
import json
from sneaky_claude import cli, fetch as F
from sneaky_claude.fetch import Result

def _fake_result():
    return Result("https://x.com/final", "Title", 200, "text/html",
                  "# Heading\n\nBody.", False, None, False)

def test_cli_prints_header_and_body(monkeypatch, capsys):
    async def fake_fetch(url, **kw): return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    code = cli.main(["https://x.com"])
    out = capsys.readouterr().out
    assert code == 0
    assert "https://x.com/final" in out
    assert "Title" in out
    assert "Body." in out

def test_cli_json_mode(monkeypatch, capsys):
    async def fake_fetch(url, **kw): return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    code = cli.main(["https://x.com", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["final_url"] == "https://x.com/final"
    assert payload["markdown"] == "# Heading\n\nBody."

def test_cli_error_returns_nonzero(monkeypatch, capsys):
    async def boom(url, **kw): raise RuntimeError("nav failed")
    monkeypatch.setattr(F, "fetch", boom)
    code = cli.main(["https://x.com"])
    assert code != 0
    assert "nav failed" in capsys.readouterr().err
```

- [ ] **Step 3: Run to verify failure**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL — module/functions not defined.

- [ ] **Step 4: Implement `cli.py`**

Create `src/sneaky_claude/cli.py`:
```python
from __future__ import annotations
import argparse, asyncio, json, sys

from . import fetch as _fetch

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sneaky-fetch",
                                description="Render a URL in Chromium and return Markdown.")
    p.add_argument("url")
    p.add_argument("--full", action="store_true",
                   help="Whole-page conversion (WebFetch parity) instead of main-content extraction")
    p.add_argument("--screenshot", action="store_true", help="Also save a full-page PNG")
    p.add_argument("--raw", action="store_true", help="Emit rendered HTML, no Markdown conversion")
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--json", action="store_true", dest="as_json")
    return p

def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        r = asyncio.run(_fetch.fetch(args.url, full=args.full, screenshot=args.screenshot,
                                     raw=args.raw, timeout=args.timeout))
    except Exception as e:  # noqa: BLE001 — surface any failure to stderr
        print(f"sneaky-fetch error: {e}", file=sys.stderr)
        return 1
    if args.as_json:
        payload = {
            "final_url": r.final_url, "title": r.title, "status": r.status,
            "content_type": r.content_type, "truncated": r.truncated,
            "screenshot": r.screenshot,
            ("file_note" if r.is_binary else "markdown"): r.body,
        }
        print(json.dumps(payload, indent=2))
        return 0
    header = f"URL: {r.final_url}\nTitle: {r.title or '(none)'}\nStatus: {r.status}"
    if r.screenshot:
        header += f"\nScreenshot: {r.screenshot}"
    print(header + "\n" + "-" * 60 + "\n" + r.body)
    return 0

def run() -> None:  # console-script entry point
    raise SystemExit(main())
```

- [ ] **Step 5: Run tests to verify pass**

Run: `uv run pytest tests/test_cli.py -v`
Expected: PASS (3 tests).

- [ ] **Step 6: Verify the installed command works end-to-end (live)**

```bash
uv run sneaky-fetch https://example.com
```
Expected: header with `URL: https://example.com/`, `Title: Example Domain`, `Status: 200`, then Markdown containing "Example Domain" and the "More information..." link.

- [ ] **Step 7: Commit**

```bash
git add src/sneaky_claude/cli.py tests/test_cli.py pyproject.toml
git commit -m "feat: sneaky-fetch CLI entry point"
```

---

### Task 6: Claude integration — hook, skill, settings

**Files:**
- Create: `claude/hooks/block-webfetch.sh`, `claude/skills/sneaky-fetch/SKILL.md`, `claude/settings.snippet.json`

**Interfaces:**
- Produces: the source-of-truth Claude config files linked into `~/.claude` by Task 7.

- [ ] **Step 1: Verify the PreToolUse blocking contract**

Confirm against the installed Claude Code (v2.1.201) how a `PreToolUse` hook denies a call. Primary mechanism: **exit code 2 with a message on stderr blocks the tool and feeds stderr back to Claude.** If unsure, dispatch the `claude-code-guide` agent with: "For Claude Code v2.1.201, exact PreToolUse hook contract to DENY a tool call and surface a message to the model — exit code 2 + stderr, or JSON on stdout? Give the canonical form." Record the confirmed contract before writing the script.

- [ ] **Step 2: Write the hook script**

Create `claude/hooks/block-webfetch.sh`:
```bash
#!/usr/bin/env bash
# PreToolUse hook (matcher: WebFetch). Blocks the built-in and redirects to sneaky-fetch.
# Reads the tool-call JSON on stdin (ignored — the matcher already scoped us to WebFetch).
cat >/dev/null
echo "WebFetch is disabled in this environment. Use the bot-evading replacement instead:" >&2
echo "  Run via Bash:  sneaky-fetch <url>" >&2
echo "  Flags: --full (whole-page, WebFetch-style), --screenshot, --raw, --json, --timeout N" >&2
echo "It renders JavaScript and evades bot detection; binary/PDF/image is saved to a file whose path is printed (Read that path for vision)." >&2
exit 2
```
Make executable: `chmod +x claude/hooks/block-webfetch.sh`. If Step 1 found JSON-on-stdout is required instead, replace the `echo … >&2; exit 2` block with the confirmed JSON deny payload.

- [ ] **Step 3: Write the settings snippet**

Create `claude/settings.snippet.json`:
```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "WebFetch",
        "hooks": [
          { "type": "command", "command": "$HOME/.claude/hooks/block-webfetch.sh" }
        ]
      }
    ]
  }
}
```

- [ ] **Step 4: Write the skill**

Create `claude/skills/sneaky-fetch/SKILL.md`:
```markdown
---
name: sneaky-fetch
description: Use whenever you need to fetch, read, or retrieve the contents of a URL / web page. The built-in WebFetch is disabled; this renders JavaScript and evades bot detection.
---

# sneaky-fetch — fetching web pages

The built-in WebFetch tool is disabled. To read any URL, run the `sneaky-fetch`
command via Bash. It drives real Chromium (undetected), so it works on JS-heavy
and bot-protected pages that WebFetch cannot reach.

## Usage

    sneaky-fetch <url>              # main-content Markdown (default)
    sneaky-fetch <url> --full       # whole-page conversion (WebFetch-style)
    sneaky-fetch <url> --raw        # rendered HTML, no conversion
    sneaky-fetch <url> --screenshot # also save a full-page PNG (path printed)
    sneaky-fetch <url> --json       # structured envelope
    sneaky-fetch <url> --timeout 60 # navigation timeout (seconds)

## Interpreting output

- Text/HTML pages print a short header (final URL, title, status) then Markdown.
- Binary content (images, PDFs) is NOT rendered inline: it is saved to a file and
  the path is printed as `Binary content (<type>, <size>) saved to <path>`. If you
  need to interpret it visually, use the Read tool on that path (Read has vision).
- `--screenshot` likewise prints a PNG path you can Read for a visual of the page.

## Notes

- Use WebSearch to discover URLs, then sneaky-fetch to read them.
- If a fetch times out or hits a challenge, retry with a larger `--timeout`.
```

- [ ] **Step 5: Commit**

```bash
git add claude/
git commit -m "feat: Claude integration — WebFetch-block hook, skill, settings snippet"
```

---

### Task 7: install.sh, README, and end-to-end verification

**Files:**
- Create: `install.sh`, `README.md`, `tests/test_live_smoke.py`

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1: Write the opt-in live smoke test**

Create `tests/test_live_smoke.py`:
```python
import os, pytest
from sneaky_claude.fetch import fetch

pytestmark = pytest.mark.skipif(
    os.environ.get("SNEAKY_LIVE_TESTS") != "1",
    reason="set SNEAKY_LIVE_TESTS=1 to run live network tests",
)

async def test_live_example_com():
    r = await fetch("https://example.com")
    assert r.status == 200
    assert r.is_binary is False
    assert "Example Domain" in r.body
```

- [ ] **Step 2: Run the smoke test live**

Run: `SNEAKY_LIVE_TESTS=1 uv run pytest tests/test_live_smoke.py -v`
Expected: PASS. (Without the env var it is skipped.)

- [ ] **Step 3: Write `install.sh`**

Create `install.sh`:
```bash
#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

echo "Installing sneaky-fetch on PATH via uv..."
uv tool install --from "$REPO" sneaky-claude --force

echo "Linking hook and skill into $CLAUDE_DIR ..."
mkdir -p "$CLAUDE_DIR/hooks" "$CLAUDE_DIR/skills"
ln -sf "$REPO/claude/hooks/block-webfetch.sh" "$CLAUDE_DIR/hooks/block-webfetch.sh"
ln -sf "$REPO/claude/skills/sneaky-fetch" "$CLAUDE_DIR/skills/sneaky-fetch"

echo
echo "MANUAL STEP: merge claude/settings.snippet.json into $CLAUDE_DIR/settings.json"
echo "(the hooks.PreToolUse block with matcher \"WebFetch\"). If jq is available:"
echo "  jq -s '.[0] * .[1]' \"$CLAUDE_DIR/settings.json\" \"$REPO/claude/settings.snippet.json\" > /tmp/merged && mv /tmp/merged \"$CLAUDE_DIR/settings.json\""
echo "Then run 'which sneaky-fetch' to confirm it is on PATH."
```
Make executable: `chmod +x install.sh`.

- [ ] **Step 4: Write `README.md`**

Create `README.md` documenting: what it is (WebFetch replacement), why (JS render + bot evasion), install (`./install.sh` + the manual settings merge), usage (mirror the SKILL.md usage block), the binary/screenshot → Read-for-vision note, and that it targets Python 3.12 with system Chromium (`SNEAKY_BROWSER_PATH` override).

- [ ] **Step 5: Run the full test suite**

Run: `uv run pytest -v`
Expected: all unit tests pass; live smoke test skipped (no env var).

- [ ] **Step 6: Install and verify the command is on PATH**

```bash
./install.sh
which sneaky-fetch && sneaky-fetch https://example.com | head -5
```
Expected: `sneaky-fetch` resolves on PATH; output shows the example.com header + Markdown.

- [ ] **Step 7: Verify the hook actually blocks WebFetch (manual, in a Claude session)**

After merging the settings snippet, in a Claude Code session attempt a WebFetch. Expected: the call is denied and the stderr redirect message ("Use ... sneaky-fetch <url>") is surfaced to the model. If not blocked, revisit Task 6 Step 1's contract.

- [ ] **Step 8: Commit**

```bash
git add install.sh README.md tests/test_live_smoke.py
git commit -m "feat: installer, README, live smoke test"
```

---

## Self-Review

**Spec coverage:**
- zendriver / JS render / bot evasion → Task 4 (`render`). ✓
- Markdown default + `--full` (trafilatura / markdownify) → Task 3. ✓
- Binary → saved file + WebFetch-style note; Read-for-vision → Task 2 + fetch routing + SKILL.md. ✓
- `--screenshot`, `--raw`, `--timeout`, `--json`, 1 MiB cap, http→https → Tasks 3–5. ✓
- Hook blocks WebFetch + skill; global `~/.claude`; WebSearch untouched → Tasks 6–7. ✓
- Python 3.12 pin; Chromium autodetect + `SNEAKY_BROWSER_PATH` → Task 1 + Global Constraints + `resolve_browser`. ✓
- Fixture-based unit tests + opt-in live smoke → Tasks 2–5, 7. ✓
- Out-of-scope (LLM summarization, caching, domain preflight) → not implemented, per spec. ✓

**Placeholder scan:** No TBD/TODO. The two "verify against installed version" steps (Task 1 API notes, Task 6 hook contract) are genuine verification of third-party contracts and carry concrete default code plus a fallback instruction — not deferred work.

**Type consistency:** `Result` fields are produced in Task 4 and consumed identically in Task 5 (`.final_url/.title/.status/.content_type/.body/.truncated/.screenshot/.is_binary`). `to_markdown -> (str, bool)` produced in Task 3, consumed in Task 4. `is_binary/persist/binary_note/human_size/ext_for` signatures consistent between Task 2 and Task 4. `sniff/render/fetch` signatures consistent between Task 4 and Task 5. ✓
