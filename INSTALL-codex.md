# Install Evigauge on OpenAI Codex CLI

The Codex distribution lives in [`dist/codex/`](dist/codex/). It carries the four skills
(`instrument`, `secure`, `log`, `compress`), the pxcore MCP tools, and the dev-log Stop hook
— the same capabilities as the Claude Code plugin, packaged for Codex.

## Option A — marketplace (git)

```
codex plugin marketplace add evigauge-org/evigauge-cli-plugin
/plugins          # pick "evigauge", install
```

The plugin root is `dist/codex/` (manifest `.codex-plugin/plugin.json`, skills under
`.agents/skills/`). After install, invoke a skill with `$evigauge-instrument` (or pick it
from the `/skills` list; the model can also invoke it on its own).

## Option B — local install script (per project / CLI)

From a checkout:

```bash
./dist/codex/install.sh
```

This:

1. copies the skills into `./.agents/skills/` (set `AGENTS_DIR` to override),
2. registers the **pxcore** MCP server with `codex mcp add pxcore` pointing at the bundled
   self-locating shim `dist/codex/bin/pxcore-mcp` by **absolute** path (Codex's
   `config.toml` does no path interpolation, so the shim resolves its own `vendor/`),
3. adds the **evigauge** MCP server (log in once with `codex mcp login evigauge`), and
4. installs the dev-log **Stop hook** into `~/.codex/`.

### Why the `~/.codex` Stop hook

Codex fires **plugin-bundled** hooks reliably in the **desktop app**, but the CLI's hook
surface has historically only loaded hooks from `~/.codex/hooks.json`. So `install.sh`
writes the dev-log nudge there as well (`~/.codex/evigauge-devlog.py` +
`~/.codex/devlog_core.py`, wired by `~/.codex/hooks.json`). Desktop users get it from the
bundled `dist/codex/hooks/hooks.json`; CLI users get it from `~/.codex/`. Both paths run the
same logic and both **fail open** — if anything goes wrong the turn is never blocked.

> **Verify after install:** run `codex mcp list` and confirm `pxcore` is present; finish a
> turn in a repo that ran the dev-log init and confirm the enrichment nudge fires. If your
> Codex build loads plugin hooks in the CLI too, the `~/.codex` copy is harmless (it only
> nudges when entries are pending and never double-blocks — it gates on `stop_hook_active`).

## pxcore token compression

The four pxcore MCP tools (`pxcore_read/run/grep/view`) are available once the MCP server is
registered. For system-prompt + history compression, run the standalone `pxcore-proxy` and
point your OpenAI-SDK client at it with `OPENAI_BASE_URL` — the proxy detects the OpenAI
request shape automatically (or pin it with `PXCORE_PROVIDER=openai`).

## Updating

Pull the repo; `dist/codex/` is regenerated and committed by maintainers. Re-run
`install.sh` (or reinstall from the marketplace) to pick up changes.
