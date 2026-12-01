#!/bin/sh
# music21-mcp installer for macOS and Linux.
#   curl -LsSf https://raw.githubusercontent.com/SimonsonM/music21-mcp/main/install.sh | sh
# Installs uv (if missing), installs music21-mcp as a command, then connects it to Claude Desktop / Claude Code.
set -eu

REPO="${MUSIC21_MCP_SOURCE:-git+https://github.com/SimonsonM/music21-mcp}"

say() { printf '\n==> %s\n' "$1"; }

if ! command -v uv >/dev/null 2>&1; then
    say "Installing uv (Python package manager from Astral)"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
    export PATH
fi

say "Installing music21-mcp"
uv tool install --force --python 3.12 "$REPO"
PATH="$(uv tool dir --bin):$PATH"
export PATH

say "Connecting it to Claude"
music21-mcp setup "$@"

say "Done. Quit and reopen Claude Desktop, then ask it something like:"
echo '    "Find Bach chorale BWV 66.6, tell me its key, and show the first four measures as sheet music."'
