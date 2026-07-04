# sneaky-claude — bot-evading WebFetch replacement

**Date:** 2026-07-04
**Status:** Design (awaiting review)

## Purpose

Replace Claude Code's built-in `WebFetch` tool with a browser-driven fetcher that
renders JavaScript and evades bot detection (Cloudflare, SPA gating, etc.), while
returning output in the same shape WebFetch produces (Markdown, or a saved-file path
for binary content). WebFetch does a plain HTTP GET with no JS execution, so it fails
on JS-heavy and bot-protected pages; this project closes that gap.

### Background: what the real WebFetch does

Confirmed by disassembling the installed Claude Code binary (v2.1.201):

- Plain HTTP GET via axios (`maxRedirects:0`, manual same-origin redirect handling,
  `Accept: "text/markdown, text/html, */*"`, custom `Claude-User` UA). No browser, no JS.
- Preflight domain allowlist check against `api.anthropic.com/api/web/domain_info`.
- If `content-type` includes `text/html`: convert with **Turndown** (JS lib),
  `new TurndownService()` with default options, only `.remove(["style","script",
  "noscript","iframe"])` — **no main-content extraction**. Input capped at 1 MiB
  (`NRl = 1048576`); truncation note appended; on error falls back to raw HTML.
- Non-HTML text (`text/*`, JSON, XML, JS) passed through unchanged.
- Binary (image/*, application/pdf, …): written to a temp file; the model receives a
  text note `Binary content (image/png, 48 KB) saved to <path>`. Vision happens only
  on a later `Read` of that path.

This project deliberately **improves on** WebFetch by adding optional main-content
extraction, but preserves its output contract so it is a drop-in mental replacement.

## Decisions (from brainstorming)

| Decision | Choice |
|----------|--------|
| Browser-automation library | **zendriver** (maintained nodriver fork, CDP-based, undetected) |
| Primary output | **Markdown** (binary → saved file + path, mirroring WebFetch) |
| HTML→Markdown strategy | **Both**: default main-content extraction (trafilatura); `--full` flag for WebFetch-style whole-page conversion (markdownify) |
| Enforcement | **Hook blocks WebFetch + skill** — PreToolUse hook denies WebFetch and redirects to the command; skill wraps the fetcher |
| Config scope | **Global** `~/.claude` — replacement applies in every project |
| Python version | **Pinned to 3.12** via `uv python pin` (avoid bleeding-edge lxml/zendriver breakage on 3.14) |
| Browser | System Chromium at `/usr/bin/chromium`, overridable via `SNEAKY_BROWSER_PATH` |

## Architecture

`uv`-managed Python project exposing a console command `sneaky-fetch`.

```
~/Devel/sneaky-claude/
├── pyproject.toml              # uv project; deps: zendriver, trafilatura, markdownify
├── .python-version             # 3.12 (uv python pin)
├── README.md
├── src/sneaky_claude/
│   ├── __init__.py
│   ├── fetch.py                # orchestrator: launch → navigate → wait → route by content-type
│   ├── extract.py              # HTML → Markdown (trafilatura default; markdownify for --full/fallback)
│   ├── binary.py               # binary/image/PDF detection + persist-to-file (WebFetch-style note)
│   └── cli.py                  # argparse → `sneaky-fetch`
├── claude/                     # source of truth for the Claude integration
│   ├── hooks/block-webfetch.sh
│   ├── skills/sneaky-fetch/SKILL.md
│   └── settings.snippet.json
├── tests/                      # fixture-based extract/binary tests + 1 opt-in live smoke test
└── install.sh                  # `uv tool install .` + link claude/ into ~/.claude, merge settings
```

### Units and responsibilities

- **`fetch.py`** — Launch Chromium via zendriver (headless, autodetected binary), navigate
  to the URL, wait for load / network settle (with a bounded timeout and a longer wait when a
  Cloudflare challenge is detected), then read the response content-type and dispatch:
  HTML → `extract.py`; binary → `binary.py`; other text → passed through. Assembles the
  output header (final URL after redirects, page title, HTTP status). Depends on: zendriver,
  extract, binary. Single entry: `async def fetch(url, *, full, screenshot, timeout) -> Result`.
- **`extract.py`** — Pure function `to_markdown(html, *, full) -> str`. Default: `trafilatura.extract(html, output_format="markdown")`; if it yields nothing, fall back to markdownify over noise-stripped HTML. `--full`: skip trafilatura, strip only `script/style/noscript/iframe`, markdownify the whole DOM (WebFetch parity). Enforces the 1 MiB cap + truncation note. No I/O — trivially unit-testable with HTML fixtures.
- **`binary.py`** — `is_binary(content_type) -> bool` (same predicate logic as WebFetch's `Hbo`: not `text/*`, not JSON/XML/JS) and `persist(bytes, content_type, tmpdir) -> path`, returning the `Binary content (type, size) saved to <path>` note. No network.
- **`cli.py`** — Parse args, run `fetch`, print header + body to stdout, errors to stderr, exit codes. Flags: `--full`, `--screenshot`, `--timeout N`, `--json`, `--raw`.

### Data flow

```
I want a page
  → (habit) WebFetch
  → PreToolUse hook denies + prints redirect message
  → Bash: sneaky-fetch <url>
  → zendriver renders JS / passes bot checks
  → route by content-type:
       HTML   → trafilatura/markdownify → Markdown to stdout
       binary → saved to temp file → "…saved to <path>" note
  → I read the Markdown
  → Read the saved PNG/binary path only when vision is required
```

WebSearch is left untouched (still needed to discover URLs).

## CLI contract

```
sneaky-fetch <url> [--full] [--screenshot] [--timeout SECONDS] [--json] [--raw]
```

- `<url>` — required. `http://` upgraded to `https://` (WebFetch parity).
- `--full` — whole-page WebFetch-style conversion instead of main-content extraction.
- `--screenshot` — also save a full-page PNG; print its path (off by default).
- `--timeout` — navigation/render timeout in seconds (default 30).
- `--json` — emit a JSON envelope `{final_url, title, status, content_type, markdown|file_path, truncated}` instead of human text.
- `--raw` — emit post-JS rendered HTML with no Markdown conversion.
- **stdout:** header (final URL, title, status) + Markdown body, or the binary saved-path note.
- **stderr + non-zero exit:** navigation errors, timeouts, non-2xx, browser-launch failures.

## Claude integration (global `~/.claude`)

- **Hook** — `PreToolUse` with matcher `WebFetch`. `block-webfetch.sh` exits with the
  blocking status and prints to stderr: *"WebFetch is disabled here — run
  `sneaky-fetch <url>` via Bash instead (JS-rendered, bot-evading)."* Makes fallback to
  the built-in impossible. **The exact hook contract (JSON output vs. exit code 2) will be
  verified against the installed Claude Code version during implementation** (via the
  `claude-code-guide` agent if needed) before finalizing the script.
- **Skill** — `sneaky-fetch/SKILL.md`, triggers on "fetch/read a URL". Teaches the flow:
  run the command, interpret the Markdown, `Read` any returned screenshot/binary path for
  vision. Documents `--full`, `--screenshot`, `--raw`.
- **`settings.snippet.json`** — the `hooks.PreToolUse` block to merge into
  `~/.claude/settings.json`.
- **`install.sh`** — `uv tool install .` (puts `sneaky-fetch` on PATH), symlinks
  `claude/hooks` and `claude/skills` into `~/.claude`, and merges the settings snippet.
  Repo stays the source of truth.

## Error handling

- Browser launch failure (missing/incompatible Chromium) → clear stderr message naming
  `SNEAKY_BROWSER_PATH`, non-zero exit.
- Navigation timeout → stderr note with the elapsed timeout, non-zero exit.
- Non-2xx HTTP status → reported in header/JSON; body still returned if present.
- Cloudflare / JS challenge → bounded extra wait; if still blocked, report it explicitly
  rather than returning a challenge page as if it were content.
- Extraction yields nothing → automatic fallback to whole-page markdownify (never silently
  return empty).
- 1 MiB output cap with an explicit truncation marker (WebFetch parity).

## Testing

- **Unit (no network):** `extract.py` against saved HTML fixtures → expected Markdown, for
  both default and `--full` modes, plus the empty-extraction fallback path. `binary.py`
  content-type routing and persisted-note formatting.
- **Integration (opt-in):** one live smoke test against `example.com` gated behind an env
  flag (e.g. `SNEAKY_LIVE_TESTS=1`) so offline/CI runs stay green.

## Out of scope (YAGNI)

- The LLM-extraction/summarization step WebFetch does (prompt → focused answer). The main
  Claude session does that reasoning over the returned Markdown.
- Response caching (WebFetch's ~15 min cache). May be added later; not needed for v1.
- Domain allowlist/blocklist preflight (that is an Anthropic-side policy control).
