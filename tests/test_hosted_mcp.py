"""The hosted Evigauge MCP server ships in every harness, in the shape that harness reads."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _servers(path):
    with open(os.path.join(ROOT, "dist", path)) as f:
        return json.load(f)["mcpServers"]


def test_each_harness_has_it_beside_pxcore():
    http = {"type": "http", "url": "https://mcp.evigauge.ai"}
    for path, want in (("claude/.mcp.json", http), ("codex/.mcp.json", http),
                       ("antigravity/mcp_config.json", {"serverUrl": "https://mcp.evigauge.ai"})):
        servers = _servers(path)
        assert servers["evigauge"] == want and "command" in servers["pxcore"], path


def test_codex_script_adds_it():
    with open(os.path.join(ROOT, "dist", "codex", "install.sh")) as f:
        assert "codex mcp add evigauge --url https://mcp.evigauge.ai" in f.read()
