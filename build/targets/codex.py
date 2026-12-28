"""Codex CLI distribution.

Layout: .codex-plugin/plugin.json + .agents/skills/evigauge-*/ (+ agents/openai.yaml) +
.mcp.json (pxcore via the self-locating shim) + hooks/ (Codex Stop wrapper) +
.agents/plugins/marketplace.json + install.sh (CLI path: codex mcp add + ~/.codex hooks).
"""
from __future__ import annotations

import os

from neutralize import neutralize_body
from targets._common import (copy_hook_files, copy_shim, copy_skill, copy_vendor,
                             hosted_servers, write_json, write_text)

_INSTALL_SH = """#!/usr/bin/env bash
# Evigauge — Codex CLI install (non-plugin path). Run from anywhere.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"

# 1. Skills -> ./.agents/skills (per-project) unless AGENTS_DIR overrides.
DEST="${AGENTS_DIR:-.agents}/skills"
mkdir -p "$DEST"
cp -R "$DIR/.agents/skills/." "$DEST/"

# 2. pxcore MCP server. config.toml has no path interpolation, so register the shim by
#    ABSOLUTE path (the shim self-locates its vendor dir).
codex mcp add pxcore --env PXCORE_MODEL=claude-fable-5 -- "$DIR/bin/pxcore-mcp" || \\
  echo "note: 'codex mcp add' failed — add pxcore to ~/.codex/config.toml manually."

# 3. Evigauge MCP server: what your dashboard shows, for the agent. Then: codex mcp login evigauge
codex mcp add evigauge --url https://mcp.evigauge.ai || \\
  echo "note: could not add evigauge. Run: codex mcp add evigauge --url https://mcp.evigauge.ai"

# 4. Dev-log Stop hook for the CLI (plugin-bundled hooks may fire only in the desktop app).
mkdir -p "$HOME/.codex"
cp "$DIR/hooks/codex.py" "$HOME/.codex/evigauge-devlog.py"
cp "$DIR/hooks/devlog_core.py" "$HOME/.codex/devlog_core.py"
cat > "$HOME/.codex/hooks.json" <<JSON
{ "Stop": [ { "hooks": [ { "type": "command",
  "command": "python3 \\"$HOME/.codex/evigauge-devlog.py\\"", "timeout": 30 } ] } ] }
JSON
echo "Evigauge installed for Codex CLI."
"""


def _openai_yaml(slug: str, description: str) -> str:
    title = "Evigauge " + slug.capitalize()
    short = description.split(".")[0][:120]
    return (f"interface:\n  display_name: \"{title}\"\n  short_description: \"{short}\"\n")


def emit(src: dict, dist: str) -> None:
    meta = src["meta"]
    write_json(os.path.join(dist, ".codex-plugin", "plugin.json"), {
        "name": meta["name"],
        "version": meta["version"],
        "description": meta["description"],
    })

    for sk in src["skills"]:
        name = sk["dir"]  # keep the evigauge- prefix (no plugin namespace on Codex)
        dest = os.path.join(dist, ".agents", "skills", name)
        copy_skill(sk, dest, "codex", name)
        md = open(os.path.join(sk["path"], "SKILL.md"), encoding="utf-8").read()
        desc = next((ln.split(":", 1)[1].strip() for ln in md.splitlines()
                     if ln.startswith("description:")), name)
        write_text(os.path.join(dest, "agents", "openai.yaml"),
                   _openai_yaml(sk["slug"], neutralize_body(desc, "codex")))

    copy_shim(src["root"], dist)
    srv = src["mcp"]["servers"][0]
    write_json(os.path.join(dist, ".mcp.json"), {
        "mcpServers": {srv["name"]: {"command": "bin/pxcore-mcp", "args": [],
                                     "env": dict(srv.get("env", {}))},
                       **hosted_servers(src)}
    })

    wrapper = copy_hook_files(src, dist, "codex")
    write_json(os.path.join(dist, "hooks", "hooks.json"), {
        "Stop": [{"hooks": [{"type": "command",
                  "command": "python3 hooks/" + wrapper, "timeout": 30}]}]
    })

    write_json(os.path.join(dist, ".agents", "plugins", "marketplace.json"), {
        "name": "evigauge",
        "plugins": [{"name": "evigauge", "source": {"source": "local", "path": "./"},
                     "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                     "category": "Productivity"}],
    })

    write_text(os.path.join(dist, "install.sh"), _INSTALL_SH, executable=True)
    copy_vendor(src["root"], dist)
