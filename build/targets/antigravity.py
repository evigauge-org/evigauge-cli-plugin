"""Google Antigravity distribution.

Layout: plugin.json (root manifest) + .agents/skills/evigauge-*/ (minimal frontmatter,
invoke as /evigauge-<n>) + mcp_config.json (pxcore via ${PLUGIN_ROOT}/vendor — Antigravity
interpolates the plugin root, so no shim is needed) + hooks.json (Antigravity Stop wrapper).
"""
from __future__ import annotations

import os

from targets._common import copy_hook_files, copy_skill, copy_vendor, hosted_servers, write_json


def emit(src: dict, dist: str) -> None:
    meta = src["meta"]
    write_json(os.path.join(dist, "plugin.json"), {
        "name": meta["name"],
        "version": meta["version"],
        "description": meta["description"],
        "author": meta["author"],
        "homepage": meta.get("homepage"),
        "license": meta.get("license"),
    })

    for sk in src["skills"]:
        name = sk["dir"]  # keep the evigauge- prefix; Antigravity invokes as /evigauge-<n>
        copy_skill(sk, os.path.join(dist, ".agents", "skills", name), "antigravity", name)

    srv = src["mcp"]["servers"][0]
    env = {"PYTHONPATH": "${PLUGIN_ROOT}/" + srv["vendor"]}
    env.update(srv.get("env", {}))
    write_json(os.path.join(dist, "mcp_config.json"), {
        "mcpServers": {srv["name"]: {"command": "python3", "args": ["-m", srv["module"]],
                                     "env": env},
                       **hosted_servers(src, "serverUrl")}
    })

    wrapper = copy_hook_files(src, dist, "antigravity")
    write_json(os.path.join(dist, "hooks.json"), {
        "evigauge-devlog": {"Stop": [{"type": "command",
                            "command": 'python3 "${PLUGIN_ROOT}/hooks/' + wrapper + '"',
                            "timeout": 15}]}
    })

    copy_vendor(src["root"], dist)
