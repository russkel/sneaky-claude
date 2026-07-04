---
name: sneaky-fetch
description: Use whenever you need to fetch, read, or retrieve the contents of a URL / web page. The built-in WebFetch is disabled; this renders JavaScript and evades bot detection.
---

# sneaky-fetch — fetching web pages

The built-in WebFetch tool is disabled. To read any URL, run the `sneaky-fetch`
command via Bash. It drives real Chromium (undetected), so it works on JS-heavy
and bot-protected pages that WebFetch cannot reach.

## Prerequisites

The `sneaky-fetch` command must be on your PATH (it ships with the sneaky-claude package):

    command -v sneaky-fetch || uv tool install --from "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/marketplaces/sneaky-claude" sneaky-claude

## Usage

    sneaky-fetch <url>              # main-content Markdown (default)
    sneaky-fetch <url> --full       # whole-page conversion (WebFetch-style)
    sneaky-fetch <url> --raw        # rendered HTML, no conversion
    sneaky-fetch <url> --screenshot # also save a full-page PNG (path printed)
    sneaky-fetch <url> --json       # structured envelope
    sneaky-fetch <url> --timeout 60 # navigation timeout (seconds)
    sneaky-fetch <url> --proxy <url> # route through a proxy, e.g. socks5://127.0.0.1:9050

## Interpreting output

- Text/HTML pages print a short header (final URL, title, status) then Markdown.
- Binary content (images, PDFs) is NOT rendered inline: it is saved to a file and
  the path is printed as `Binary content (<type>, <size>) saved to <path>`. If you
  need to interpret it visually, use the Read tool on that path (Read has vision).
- `--screenshot` likewise prints a PNG path you can Read for a visual of the page.

## Notes

- Use WebSearch to discover URLs, then sneaky-fetch to read them.
- If a fetch times out or hits a challenge, retry with a larger `--timeout`.
- `--proxy` routes the fetch through Chromium's `--proxy-server` (supports
  `http://`, `https://`, `socks5://`). When `--proxy` is set the pre-render
  content-type sniff is skipped to avoid leaking your real IP/DNS, so
  binary/PDF content-type routing is NOT applied on proxied fetches — the page
  is rendered instead. Authenticated proxies (user:pass) are not yet supported.
