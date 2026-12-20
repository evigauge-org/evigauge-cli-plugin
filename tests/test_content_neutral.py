"""Cross-target guard: non-Claude dists carry no Claude-only tokens, and the Claude dist
still does (positive control — proves neutralization is targeted, not a blanket wipe).
Also validates each dist's manifest. Consolidates the per-target leak checks into one gate."""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
CLAUDE_TOKENS = ("Claude Code", "/evigauge:", "${CLAUDE_PLUGIN_ROOT}")
TEXT_EXT = (".md", ".json", ".yaml", ".yml", ".sh", ".py", ".toml")


def _build():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "build", "build.py"), "build"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr


def _text_files(target):
    base_dir = os.path.join(DIST, target)
    for base, _, files in os.walk(base_dir):
        if os.sep + "vendor" in base:
            continue
        for f in files:
            if f.endswith(TEXT_EXT):
                yield os.path.join(base, f)


def test_non_claude_dists_have_no_claude_tokens():
    _build()
    for target in ("codex", "antigravity"):
        for path in _text_files(target):
            txt = open(path, encoding="utf-8", errors="ignore").read()
            # The fixed dispatch-target triple names all three agents on purpose.
            txt = re.sub(r"Claude Code(?=\s*[,/]\s*Codex)", "", txt)
            for tok in CLAUDE_TOKENS:
                assert tok not in txt, (target, path, tok)


def test_claude_dist_retains_its_tokens():
    """Positive control: neutralization must NOT strip Claude's own form."""
    _build()
    blob = "".join(open(p, encoding="utf-8", errors="ignore").read() for p in _text_files("claude"))
    assert "${CLAUDE_PLUGIN_ROOT}" in blob
    assert "/evigauge:" in blob


def test_every_dist_manifest_names_evigauge():
    _build()
    manifests = {
        "claude": os.path.join(DIST, "claude", ".claude-plugin", "plugin.json"),
        "codex": os.path.join(DIST, "codex", ".codex-plugin", "plugin.json"),
        "antigravity": os.path.join(DIST, "antigravity", "plugin.json"),
    }
    for target, path in manifests.items():
        pj = json.load(open(path))
        assert pj["name"] == "evigauge", target
        assert pj["version"], target


def test_every_dist_has_six_skills():
    _build()
    skill_dirs = {
        "claude": os.path.join(DIST, "claude", "skills"),
        "codex": os.path.join(DIST, "codex", ".agents", "skills"),
        "antigravity": os.path.join(DIST, "antigravity", ".agents", "skills"),
    }
    for target, d in skill_dirs.items():
        assert len(os.listdir(d)) == 6, (target, os.listdir(d))
