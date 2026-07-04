#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

echo "Installing sneaky-fetch on PATH via uv..."
uv tool install --from "$REPO" sneaky-claude --force

echo "Linking hook and skill into $CLAUDE_DIR ..."
mkdir -p "$CLAUDE_DIR/hooks" "$CLAUDE_DIR/skills"
ln -sfn "$REPO/claude/hooks/block-webfetch.sh" "$CLAUDE_DIR/hooks/block-webfetch.sh"
ln -sfn "$REPO/claude/skills/sneaky-fetch" "$CLAUDE_DIR/skills/sneaky-fetch"

echo
echo "MANUAL STEP: merge claude/settings.snippet.json into $CLAUDE_DIR/settings.json"
echo "(the hooks.PreToolUse block with matcher \"WebFetch\"). If jq is available:"
echo "  jq -s '.[0] * .[1]' \"$CLAUDE_DIR/settings.json\" \"$REPO/claude/settings.snippet.json\" > /tmp/merged && mv /tmp/merged \"$CLAUDE_DIR/settings.json\""
echo "Then run 'which sneaky-fetch' to confirm it is on PATH."
