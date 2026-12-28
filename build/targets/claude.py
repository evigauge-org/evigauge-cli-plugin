"""Claude Code distribution: .claude-plugin/plugin.json + skills/ + .mcp.json + hooks/."""
from __future__ import annotations

import os

from targets._common import copy_hook_files, copy_skill, copy_vendor, hosted_servers, write_json


def emit(src: dict, dist: str) -> None:
    meta = src["meta"]
    write_json(os.path.join(dist, ".claude-plugin", "plugin.json"), {
        "name": meta["name"],
        "description": meta["description"],
        "version": meta["version"],
        "author": meta["author"],
        "homepage": meta.get("homepage"),
        "license": meta.get("license"),
        "skills": ["./skills/"],
    })

    # Skills keep their BARE slug (the plugin name "evigauge" provides the /evigauge: namespace).
    for sk in src["skills"]:
        copy_skill(sk, os.path.join(dist, "skills", sk["slug"]), "claude", sk["slug"])

    srv = src["mcp"]["servers"][0]
    env = {"PYTHONPATH": "${CLAUDE_PLUGIN_ROOT}/" + srv["vendor"]}
    env.update(srv.get("env", {}))
    write_json(os.path.join(dist, ".mcp.json"), {
        "mcpServers": {srv["name"]: {"command": "python3", "args": ["-m", srv["module"]],
                                     "env": env},
                       **hosted_servers(src)}
    })

    # Dev-log Stop hook: copy core + the Claude wrapper, wire hooks.json (Claude shape).
    wrapper = copy_hook_files(src, dist, "claude")
    write_json(os.path.join(dist, "hooks", "hooks.json"), {
        "description": "Evigauge dev-log nudge (no-op unless the repo ran the dev-log init).",
        "hooks": {"Stop": [{"hooks": [{"type": "command",
                  "command": 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/' + wrapper + '"'}]}]},
    })

    copy_vendor(src["root"], dist)
