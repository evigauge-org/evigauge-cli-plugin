import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build", "build.py")
AGY = os.path.join(ROOT, "dist", "antigravity")


def _build():
    r = subprocess.run([sys.executable, BUILD, "build"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr


def _frontmatter_keys(md_path):
    md = open(md_path, encoding="utf-8").read()
    fm = md[3:md.index("\n---", 3)]
    return {ln.split(":", 1)[0].strip() for ln in fm.strip().splitlines() if ln.strip()}


def test_manifest_at_root():
    _build()
    pj = json.load(open(os.path.join(AGY, "plugin.json")))
    assert pj["name"] == "evigauge"


def test_skill_dirs_prefixed_minimal_frontmatter():
    _build()
    sdir = os.path.join(AGY, ".agents", "skills")
    names = sorted(os.listdir(sdir))
    assert names == ["evigauge-compress", "evigauge-cowork", "evigauge-instrument",
                     "evigauge-investigate", "evigauge-log", "evigauge-secure"]
    for n in names:
        assert _frontmatter_keys(os.path.join(sdir, n, "SKILL.md")) == {"name", "description"}


def test_mcp_config_uses_plugin_root():
    _build()
    mcp = json.load(open(os.path.join(AGY, "mcp_config.json")))
    assert "${PLUGIN_ROOT}/vendor" in mcp["mcpServers"]["pxcore"]["env"]["PYTHONPATH"]


def test_hooks_json_wires_antigravity_stop():
    _build()
    hooks = json.load(open(os.path.join(AGY, "hooks.json")))
    blob = json.dumps(hooks)
    assert "Stop" in blob and "antigravity.py" in blob


def test_invoke_form_is_slash_prefixed():
    _build()
    body = open(os.path.join(AGY, ".agents", "skills", "evigauge-compress", "SKILL.md")).read()
    assert "/evigauge-compress" in body


def test_no_claude_tokens_in_antigravity():
    _build()
    for base, _, files in os.walk(AGY):
        if os.sep + "vendor" in base:
            continue
        for f in files:
            if f.endswith((".md", ".json", ".yaml", ".sh", ".py")):
                txt = open(os.path.join(base, f), encoding="utf-8", errors="ignore").read()
                # The fixed dispatch-target triple names all three agents on purpose.
                assert "Claude Code" not in re.sub(r"Claude Code(?=\s*[,/]\s*Codex)", "", txt), os.path.join(base, f)
                assert "/evigauge:" not in txt, os.path.join(base, f)
                assert "${CLAUDE_PLUGIN_ROOT}" not in txt, os.path.join(base, f)
