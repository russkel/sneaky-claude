#!/usr/bin/env bash
# PreToolUse hook (matcher: WebFetch). Blocks the built-in and redirects to sneaky-fetch.
# Reads the tool-call JSON on stdin (ignored — the matcher already scoped us to WebFetch).
cat >/dev/null
echo "WebFetch is disabled in this environment. Use the bot-evading replacement instead:" >&2
echo "  Run via Bash:  sneaky-fetch <url>" >&2
echo "  Flags: --full (whole-page, WebFetch-style), --screenshot, --raw, --json, --timeout N" >&2
echo "It renders JavaScript and evades bot detection; binary/PDF/image is saved to a file whose path is printed (Read that path for vision)." >&2
exit 2
