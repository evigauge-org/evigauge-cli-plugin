"""Per-target rewriting of skill bodies + frontmatter.

The canonical source is Claude-flavored (it predates multi-harness support); this module
rewrites the harness-specific tokens per target so Codex/Antigravity output carries none of
them. Claude output is a no-op on the body (identity), preserving the current plugin.
"""
from __future__ import annotations

import re
from typing import Dict

_AGENT_NAME = {"claude": "Claude Code", "codex": "Codex", "antigravity": "Antigravity"}
# Codex has NO plugin-root variable and no ${...} interpolation, so there is no var to
# substitute — a bare ${CLAUDE_PLUGIN_ROOT}/vendor is special-cased to the self-locating
# shim below, and any stray reference falls back to a plugin-root-relative path.
_PLUGIN_ROOT = {
    "claude": "${CLAUDE_PLUGIN_ROOT}",
    "codex": ".",
    "antigravity": "${PLUGIN_ROOT}",
}
_INVOKE = {
    "claude": lambda s: f"/evigauge:{s}",
    "codex": lambda s: f"$evigauge-{s}",
    "antigravity": lambda s: f"/evigauge-{s}",
}
_CLAUDE_FM_KEYS = ("name", "description", "when_to_use", "argument-hint", "user-invocable")
_MINIMAL_FM_KEYS = ("name", "description")


def neutralize_body(md: str, target: str) -> str:
    """Rewrite harness-specific tokens in a skill body for the target harness."""
    md = re.sub(r"/evigauge:([a-z][a-z0-9-]*)", lambda m: _INVOKE[target](m.group(1)), md)
    if target == "codex":
        # No plugin-root var on Codex: the bundled shim self-locates and prints its vendor dir.
        md = md.replace('"${CLAUDE_PLUGIN_ROOT}/vendor"', '"$(bin/pxcore-mcp --print-pythonpath)"')
    md = md.replace("${CLAUDE_PLUGIN_ROOT}", _PLUGIN_ROOT[target])
    if target != "claude":
        # Spare the fixed dispatch-target triple ("Claude Code, Codex or ..." / "Claude Code / Codex / ...");
        # it names all three agents as a product fact, not the host harness.
        md = re.sub(r"Claude Code(?!\s*[,/]\s*Codex)", _AGENT_NAME[target], md)
    return md


def split_frontmatter(md: str):
    """Return (frontmatter_text, body). Empty frontmatter if the doc has none."""
    if md.startswith("---"):
        end = md.find("\n---", 3)
        if end != -1:
            fm = md[3:end].strip("\n")
            body = md[end + 4:]
            return fm, body.lstrip("\n")
    return "", md


def render_skill(md: str, target: str, skill_name: str) -> str:
    """Produce the target's SKILL.md: allowed frontmatter keys + name rewrite + neutral body."""
    fm, body = split_frontmatter(md)
    allowed = _CLAUDE_FM_KEYS if target == "claude" else _MINIMAL_FM_KEYS
    out_lines = []
    seen_name = False
    for line in fm.splitlines():
        key = line.split(":", 1)[0].strip()
        if key == "name":
            out_lines.append(f"name: {skill_name}")
            seen_name = True
        elif key in allowed:
            out_lines.append(neutralize_body(line, target))  # neutralize kept values too
    if not seen_name:
        out_lines.insert(0, f"name: {skill_name}")
    new_fm = "\n".join(out_lines)
    return f"---\n{new_fm}\n---\n\n{neutralize_body(body, target)}"
