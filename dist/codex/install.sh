#!/usr/bin/env bash
# Evigauge — Codex CLI install (non-plugin path). Run from anywhere.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"

# 1. Skills -> ./.agents/skills (per-project) unless AGENTS_DIR overrides.
DEST="${AGENTS_DIR:-.agents}/skills"
mkdir -p "$DEST"
cp -R "$DIR/.agents/skills/." "$DEST/"

# 2. pxcore MCP server. config.toml has no path interpolation, so register the shim by
#    ABSOLUTE path (the shim self-locates its vendor dir).
codex mcp add pxcore --env PXCORE_MODEL=claude-fable-5 -- "$DIR/bin/pxcore-mcp" || \
  echo "note: 'codex mcp add' failed — add pxcore to ~/.codex/config.toml manually."

# 3. Evigauge MCP server: what your dashboard shows, for the agent. Then: codex mcp login evigauge
codex mcp add evigauge --url https://mcp.evigauge.ai || \
  echo "note: could not add evigauge. Run: codex mcp add evigauge --url https://mcp.evigauge.ai"

# 4. Dev-log Stop hook for the CLI (plugin-bundled hooks may fire only in the desktop app).
mkdir -p "$HOME/.codex"
cp "$DIR/hooks/codex.py" "$HOME/.codex/evigauge-devlog.py"
cp "$DIR/hooks/devlog_core.py" "$HOME/.codex/devlog_core.py"
cat > "$HOME/.codex/hooks.json" <<JSON
{ "Stop": [ { "hooks": [ { "type": "command",
  "command": "python3 \"$HOME/.codex/evigauge-devlog.py\"", "timeout": 30 } ] } ] }
JSON
echo "Evigauge installed for Codex CLI."
