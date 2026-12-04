# Install Evigauge on Google Antigravity

The Antigravity distribution lives in [`dist/antigravity/`](dist/antigravity/). It carries
the four skills (`instrument`, `secure`, `log`, `compress`), the pxcore MCP tools, and the
dev-log Stop hook — the same capabilities as the Claude Code plugin, packaged for
Antigravity.

## Install

From a checkout:

```bash
agy plugin install ./dist/antigravity
```

The plugin root is `dist/antigravity/`:

- `plugin.json` — the manifest (`name: evigauge`).
- `.agents/skills/evigauge-*/SKILL.md` — the four skills. Invoke one with
  `/evigauge-instrument` (or let the model invoke it).
- `mcp_config.json` — registers the **pxcore** MCP server. Antigravity interpolates
  `${PLUGIN_ROOT}`, so the server runs `python3 -m pxcore_mcp` with
  `PYTHONPATH=${PLUGIN_ROOT}/vendor` — no shim or absolute path needed.
- `hooks.json` — the dev-log **Stop** hook (`${PLUGIN_ROOT}/hooks/antigravity.py`). It nudges
  enrichment only on a normal task finish (`terminationReason: NO_TOOL_CALL`) and never when
  a continuation is already active, so it cannot loop. It **fails open**.

> **Verify after install:** confirm the `pxcore_*` tools appear in Antigravity's tool list,
> and that `/evigauge-instrument` resolves. Finish a turn in a repo that ran the dev-log init
> and confirm the enrichment nudge fires.

## pxcore token compression

The four pxcore MCP tools (`pxcore_read/run/grep/view`) are available once the plugin is
installed. For system-prompt + history compression, run the standalone `pxcore-proxy` and
point your Gemini client's base URL at it — the proxy detects the Gemini request shape
automatically (or pin it with `PXCORE_PROVIDER=gemini`).

## Updating

Pull the repo; `dist/antigravity/` is regenerated and committed by maintainers. Re-run
`agy plugin install ./dist/antigravity` to pick up changes.
