"""The Claude Code marketplace entry at the repo root must point at the generated
dist/claude plugin (which carries its own .claude-plugin/plugin.json)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_marketplace_points_at_dist_claude():
    mp = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
    plugin = mp["plugins"][0]
    assert plugin["name"] == "evigauge"
    src = plugin["source"]
    assert src in ("./dist/claude", "dist/claude"), src
    plugin_json = os.path.join(ROOT, src, ".claude-plugin", "plugin.json")
    assert os.path.exists(plugin_json), plugin_json
    assert json.load(open(plugin_json))["name"] == "evigauge"
