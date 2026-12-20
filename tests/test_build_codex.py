import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build", "build.py")
CODEX = os.path.join(ROOT, "dist", "codex")


def _build():
    r = subprocess.run([sys.executable, BUILD, "build"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr


def _frontmatter_keys(md_path):
    md = open(md_path, encoding="utf-8").read()
    assert md.startswith("---")
    fm = md[3:md.index("\n---", 3)]
    return {ln.split(":", 1)[0].strip() for ln in fm.strip().splitlines() if ln.strip()}


def test_skill_dirs_prefixed_and_frontmatter_name_desc_only():
    _build()
    sdir = os.path.join(CODEX, ".agents", "skills")
    names = sorted(os.listdir(sdir))
    assert names == ["evigauge-compress", "evigauge-cowork", "evigauge-instrument",
                     "evigauge-investigate", "evigauge-log", "evigauge-secure"]
    for n in names:
        keys = _frontmatter_keys(os.path.join(sdir, n, "SKILL.md"))
        assert keys == {"name", "description"}, (n, keys)


def test_args_documented_in_body():
    _build()
    body = open(os.path.join(CODEX, ".agents", "skills", "evigauge-log", "SKILL.md")).read()
    assert "init" in body and "query" in body  # argument-hint dropped → args live in body


def test_mcp_uses_shim():
    _build()
    mcp = json.load(open(os.path.join(CODEX, ".mcp.json")))
    assert mcp["mcpServers"]["pxcore"]["command"].endswith("bin/pxcore-mcp")


def test_install_sh_registers_mcp_and_hooks():
    _build()
    sh = open(os.path.join(CODEX, "install.sh")).read()
    assert "codex mcp add pxcore" in sh
    assert "$HOME/.codex" in sh  # CLI Stop-hook fallback


def test_codex_plugin_manifest():
    _build()
    pj = json.load(open(os.path.join(CODEX, ".codex-plugin", "plugin.json")))
    assert pj["name"] == "evigauge"


def test_no_claude_tokens_in_codex():
    _build()
    for base, _, files in os.walk(CODEX):
        if os.sep + "vendor" in base:
            continue
        for f in files:
            if f.endswith((".md", ".json", ".yaml", ".sh", ".py")):
                txt = open(os.path.join(base, f), encoding="utf-8", errors="ignore").read()
                # The fixed dispatch-target triple names all three agents on purpose.
                assert "Claude Code" not in re.sub(r"Claude Code(?=\s*[,/]\s*Codex)", "", txt), os.path.join(base, f)
                assert "/evigauge:" not in txt, os.path.join(base, f)
                assert "${CLAUDE_PLUGIN_ROOT}" not in txt, os.path.join(base, f)


def test_codex_calibration_uses_shim_not_plugin_root_var():
    _build()
    body = open(os.path.join(CODEX, ".agents", "skills", "evigauge-compress", "SKILL.md")).read()
    # Codex has NO plugin-root variable (real or invented) — must not emit ${*_PLUGIN_ROOT}.
    assert "PLUGIN_ROOT" not in body
    # The self-locating shim prints its own vendor path instead.
    assert "--print-pythonpath" in body
