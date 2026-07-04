# sneaky-claude

A drop-in replacement for Claude Code's built-in `WebFetch` tool that
actually works on modern, JS-heavy, bot-protected pages.

## What it is

`sneaky-claude` provides a `sneaky-fetch` CLI plus a small Claude Code
integration (a hook + a skill) that together **disable the built-in
`WebFetch` tool** in your Claude Code sessions and redirect Claude to run
`sneaky-fetch <url>` via Bash instead.

## Why

The built-in `WebFetch` tool fetches raw HTML with no JavaScript execution
and no attempt to look like a real browser, so it fails on:

- Client-side-rendered (SPA/JS-heavy) pages that return an empty shell
  without a JS runtime.
- Sites with bot/anti-scraping detection that block simple HTTP-client
  requests (missing browser fingerprint, TLS/JA3 mismatch, no cookies, etc.).

`sneaky-fetch` drives a real, undetected Chromium instance
([zendriver](https://github.com/stephanlensky/zendriver)) to render the
page like an actual browser would, then converts the result to Markdown
(via [trafilatura](https://trafilatura.readthedocs.io/) for main-content
extraction, or [markdownify](https://github.com/matthewwithanm/python-markdownify)
for whole-page conversion).

## Install

```bash
./install.sh
```

This does three things:

1. Installs the `sneaky-fetch` command on your `PATH` via `uv tool install`.
2. Symlinks `claude/hooks/block-webfetch.sh` and `claude/skills/sneaky-fetch`
   into `$HOME/.claude/hooks/` and `$HOME/.claude/skills/` (or
   `$CLAUDE_CONFIG_DIR` if set).
3. Prints a **manual step**: you must merge `claude/settings.snippet.json`
   into `$HOME/.claude/settings.json` yourself. The script does not do this
   automatically because it would blindly overwrite your existing settings
   file. If you have `jq` installed, the printed one-liner will merge it for
   you:

   ```bash
   jq -s '.[0] * .[1]' "$HOME/.claude/settings.json" "$(pwd)/claude/settings.snippet.json" \
     > /tmp/merged && mv /tmp/merged "$HOME/.claude/settings.json"
   ```

   Otherwise, hand-merge the `hooks.PreToolUse` block (matcher `"WebFetch"`)
   from `claude/settings.snippet.json` into your existing settings file.

After installing, confirm the command resolved:

```bash
which sneaky-fetch && sneaky-fetch https://example.com | head -5
```

### ⚠️ This is a global change

Installing merges a `PreToolUse` hook into your **global**
`$HOME/.claude/settings.json`, keyed only on the `WebFetch` tool matcher.
Once merged, **`WebFetch` is disabled in every Claude Code session on this
machine**, not just this project — the hook has no per-project scoping.
`WebSearch` is untouched and continues to work normally; only `WebFetch`
calls are intercepted and denied (with a message pointing Claude at
`sneaky-fetch` instead). To undo it, remove the `hooks.PreToolUse` entry
with matcher `"WebFetch"` from `$HOME/.claude/settings.json` and delete the
symlinks under `$HOME/.claude/hooks/` and `$HOME/.claude/skills/`.

## Usage

```bash
sneaky-fetch <url>              # main-content Markdown (default)
sneaky-fetch <url> --full       # whole-page conversion (WebFetch-style)
sneaky-fetch <url> --raw        # rendered HTML, no conversion
sneaky-fetch <url> --screenshot # also save a full-page PNG (path printed)
sneaky-fetch <url> --json       # structured envelope
sneaky-fetch <url> --timeout 60 # navigation timeout in seconds
sneaky-fetch <url> --proxy socks5://127.0.0.1:9050  # route through a proxy (also -p)
```

`http://` URLs are automatically upgraded to `https://`. Output is capped
at 1 MiB; if the page is larger, the Markdown is truncated and the result
is flagged as truncated (visible in `--json` output).

### Interpreting output

- Text/HTML pages print a short header (final URL, title, status) followed
  by Markdown.
- Binary content (images, PDFs, etc.) is **not** rendered inline: it is
  saved to a file, and the path is printed as
  `Binary content (<type>, <size>) saved to <path>` — mirroring how the
  built-in WebFetch surfaces binaries. If you need to interpret the file
  visually (e.g. an image), use the **Read** tool on that path — Read
  supports vision and can display images directly, which a text-only fetch
  tool cannot.
- `--screenshot` likewise saves a full-page PNG and prints its path; Read
  that path the same way to see a visual of the rendered page.

## Requirements

- Python 3.12 (pinned via `.python-version`; this project targets 3.12
  specifically, not "3.12+").
- A system Chromium (or Google Chrome) binary. `sneaky-fetch` autodetects
  it by checking, in order: `$SNEAKY_BROWSER_PATH` (if set and the path
  exists), then `/usr/bin/chromium`, `/usr/bin/chromium-browser`,
  `/usr/bin/google-chrome`.
  Set `SNEAKY_BROWSER_PATH=/path/to/chromium` to override the autodetected
  binary (e.g. non-standard install location).

## Development

```bash
uv sync
uv run pytest -v                                  # unit tests (fixtures only, no network)
SNEAKY_LIVE_TESTS=1 uv run pytest tests/test_live_smoke.py -v  # opt-in live smoke test
```

The live smoke test fetches `https://example.com` for real and is skipped
by default — set `SNEAKY_LIVE_TESTS=1` to run it.

## Out of scope

LLM-based summarization, response caching, and domain-allowlist preflight
checks are intentionally not implemented.

## Known limitations / notes

- The `status` field (and printed `Status:` header) is the HTTP status code
  from the initial plain-httpx "sniff" request, not from the browser's
  render of the page. If the sniff fails (e.g. blocked/reset by bot
  protection), the fetch falls back to a browser render and `status` is
  reported as `None` even though the render itself succeeded.
- The settings snippet and hook path in this README hardcode
  `$HOME/.claude/...`. If you use `CLAUDE_CONFIG_DIR` to point Claude Code
  at a non-default config directory, `install.sh` links into that directory
  correctly, but you'll need to adjust the hook path yourself when
  hand-merging `claude/settings.snippet.json`.
- Binary downloads are read fully into memory before being written to disk
  (no streaming to file), and non-UTF-8 non-HTML text passthrough is decoded
  with `errors="ignore"`, which can silently drop or mangle bytes. Both are
  documented follow-ups, not yet guarded against.
- When `--proxy` is set, the pre-render content-type sniff is skipped (to
  avoid leaking your real IP/DNS), so binary/PDF content-type routing is not
  applied on proxied fetches — the page is rendered. Authenticated proxies
  (user:pass) are not yet supported (would require CDP Fetch auth handling).
