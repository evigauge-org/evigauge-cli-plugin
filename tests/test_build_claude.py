import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build", "build.py")


def _run(*args):
    return subprocess.run([sys.executable, BUILD, *args], capture_output=True, text=True, cwd=ROOT)


def test_claude_dist_has_manifest_skills_mcp_hooks():
    r = _run("build")
    assert r.returncode == 0, r.stderr
    d = os.path.join(ROOT, "dist", "claude")
    assert os.path.isfile(os.path.join(d, ".claude-plugin", "plugin.json"))
    for s in ["compress", "cowork", "instrument", "investigate", "log", "secure"]:
        assert os.path.isfile(os.path.join(d, "skills", s, "SKILL.md")), s
    mcp = json.load(open(os.path.join(d, ".mcp.json")))
    assert "${CLAUDE_PLUGIN_ROOT}/vendor" in mcp["mcpServers"]["pxcore"]["env"]["PYTHONPATH"]
    hooks = json.load(open(os.path.join(d, "hooks", "hooks.json")))
    assert "Stop" in hooks["hooks"]


def test_claude_skill_keeps_evigauge_namespace():
    _run("build")
    body = open(os.path.join(ROOT, "dist", "claude", "skills", "compress", "SKILL.md")).read()
    assert "/evigauge:compress" in body  # Claude keeps the plugin-namespaced command


def test_check_mode_detects_drift():
    _run("build")
    p = os.path.join(ROOT, "dist", "claude", ".mcp.json")
    with open(p, "a") as fh:
        fh.write("\n")  # mutate committed output
    try:
        r = _run("--check")
        assert r.returncode != 0
    finally:
        _run("build")  # restore
