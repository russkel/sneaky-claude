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

Run the `uv tool install` step above to put the CLIs on your PATH — it is the
reliable step, and the `sneaky-fetch` plugin in particular needs the
`sneaky-fetch` CLI installed (otherwise WebFetch is blocked with no working
replacement). The `obtaining-books`/`obtaining-papers` skills additionally
attempt a best-effort self-install (`command -v … || uv tool install …`) on
first use, but don't rely on it.

### ⚠️ Installing the `sneaky-fetch` plugin is a global change

The `sneaky-fetch` plugin ships a `PreToolUse` hook that denies the `WebFetch`
tool in **every** Claude Code session while the plugin is enabled. `WebSearch` is
untouched. To undo it, disable/uninstall the `sneaky-fetch` plugin. The
`sneaky-tools` plugin has no hook and does not affect WebFetch.

## Usage

```bash
sneaky-fetch <url> [--full|--raw|--screenshot|--json] [--timeout 60] [--proxy socks5://…] [--no-headless]
annas-archive-fetch search "TITLE AUTHOR" [--ext pdf] [--max-results 20]
annas-archive-fetch download <md5> --out ./downloads [--no-ipfs] [--no-slow] [--list]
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
