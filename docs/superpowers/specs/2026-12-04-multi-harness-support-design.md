# Multi-harness plugin support — Claude Code + Codex CLI + Google Antigravity

- **Date:** 2026-12-04
- **Author:** lokesh@evigauge.com
- **Status:** Design — awaiting approval
- **Repo:** `evigauge-cli-plugin`

## 1. Intent & why

Today the Evigauge plugin runs only on **Claude Code**. Developers increasingly work in
**OpenAI Codex CLI** and **Google Antigravity**. We want every capability we ship —
the four skills (`instrument`, `secure`, `log`, `compress`), the `pxcore` MCP tools, and
the dev-log auto-nudge — to be **fully usable on all three harnesses**, not a half-port.

The user's direction: "everything should be usable." So parity is the bar, not a subset.

## 2. Goals / non-goals / anti-goals

**Goals**
- Full capability parity across Claude Code, Codex CLI, Antigravity.
- One canonical source of truth for skill content + MCP + hook logic; no three-way hand-sync.
- A clean install path per harness, and a CI check that fails if a distribution drifts.
- Adding a 4th harness later is a config change, not a rewrite.

**Non-goals**
- Rewriting skill *content* per harness (bodies are shared; only packaging differs).
- Publishing to external marketplaces in v1 (repo + install commands first; listing later).
- Changing backend/ingest behavior. (NOTE: this project **does** extend the SDK/pxcore —
  see §8 — because full `compress` parity requires OpenAI + Gemini proxy support. That is
  in scope; it spans the `evigauge-python-sdk` repo plus a re-vendor into the plugin.)

**Anti-goals (would make this a failure even if it "works")**
- Three divergent copies of each skill that rot out of sync.
- A harness where a capability silently degrades with no documented fallback.
- Hand-edited generated output (the generator must be the only writer of `dist/`).

## 3. Constraints

- The three formats are **young and shifting** (Antigravity changed its skills standard in
  May 2026; Codex docs migrated host late 2026). We pin to current docs and keep a
  per-harness "verify at install/CI time" list (§9).
- The skill *bodies* are Markdown and must read naturally on any harness — no
  Claude-only vocabulary baked into shared text.
- Vendored `pxcore` must resolve without assuming a fixed absolute path, and the three
  harnesses expose the plugin root differently (§7.1).

## 4. Background — how the three harnesses line up

Verified against official docs (Codex: `learn.chatgpt.com/docs/*`; Antigravity:
`antigravity.google/docs/*`).

| Concern | Claude Code | Codex CLI | Antigravity |
|---|---|---|---|
| Skill file | `skills/<n>/SKILL.md` | `.agents/skills/<n>/SKILL.md` | `.agents/skills/<n>/SKILL.md` |
| Skill frontmatter | `name`, `description`, `when_to_use`, `argument-hint`, `user-invocable` | `name`, `description` only (rich UI + MCP deps in sibling `agents/openai.yaml`) | `name`, `description` only (`disable-model-invocation` optional) |
| Invoke | `/evigauge:<n>` | `$<n>` or `/skills` picker | `/<n>` or model-decided |
| Bundled assets | per-skill `templates/` | `scripts/`/`references/`/`assets/` | `references/`/`scripts/`/`resources/` |
| MCP config | `.mcp.json` (`mcpServers`) | `config.toml` `[mcp_servers.<n>]` | `mcp_config.json` (`mcpServers`) |
| Plugin-root var | `${CLAUDE_PLUGIN_ROOT}` | **none** (no interpolation) | `${PLUGIN_ROOT}` |
| End-of-turn hook | `Stop` (hooks.json) | `Stop` (hooks.json / inline `[hooks]`) | `Stop` (hooks.json) |
| Manifest | `.claude-plugin/plugin.json` | `.codex-plugin/plugin.json` | `plugin.json` |
| Install | marketplace add (repo) | `codex plugin marketplace add org/repo` → `/plugins` | `agy plugin install ./dir` |

**The convergence** (why Approach A is cheap): the skill body + `name`/`description`
frontmatter are a near-common substrate; Codex and Antigravity use the *identical*
`.agents/skills/` path. The real work is (a) emitting three manifests + three MCP configs
+ three hook wirings, and (b) handling four concrete deltas (§7).

## 5. Approaches (considered)

- **A — Single canonical source + generator + CI drift-check (CHOSEN).** One neutral
  `src/` tree; `build.py` emits `dist/{claude,codex,antigravity}`; CI fails if committed
  `dist/` ≠ fresh build. Trades off: a generator to maintain. Chosen because parity across
  three moving formats rots fast under hand-sync, and the repo already runs this exact
  pattern (it drift-checks vendored pxcore against `SDK_VERSION`).
- **B — Shared `.agents/` tree + thin adapters, no generator.** Leaner, but Claude's loader
  needs its own layout (duplication returns) and hooks are still hand-written per tool.
- **C — Three hand-maintained packages + text-diff guard.** Simplest to stand up, worst to
  keep in parity; every skill edit is three edits.

User picked **A**.

## 6. Repo layout (Approach A)

```
evigauge-cli-plugin/
├── src/                          # CANONICAL SOURCE — the only hand-edited tree
│   ├── skills/<name>/SKILL.md    # neutral body + full frontmatter superset
│   │   └── templates/...         # bundled assets (copied verbatim per target)
│   ├── mcp/servers.json          # neutral MCP server spec (one entry: pxcore)
│   ├── hooks/
│   │   ├── devlog_core.py        # shared nudge decision + text (harness-neutral)
│   │   └── spec.json             # which events → which script, neutral
│   ├── bin/pxcore-mcp            # launcher shim (resolves sibling vendor/, §7.1)
│   └── plugin.meta.json          # name/description/version/author (single source)
├── build/
│   ├── build.py                  # generator: src/ + vendor/ → dist/<target>/
│   └── targets/{claude,codex,antigravity}.py   # per-target emitters
├── dist/                         # GENERATED — never hand-edited; committed for install
│   ├── claude/        (.claude-plugin/plugin.json, skills/, .mcp.json, hooks/)
│   ├── codex/         (.codex-plugin/plugin.json, skills/→.agents/skills, .mcp.json, hooks/, install.sh)
│   └── antigravity/   (plugin.json, skills/→.agents/skills, mcp_config.json, hooks.json, rules/)
├── vendor/                       # pxcore + pxcore_mcp (unchanged; copied into each dist)
└── docs/ ...
```

`build.py` is stdlib-only Python. Modes: `build` (regenerate `dist/`) and `--check`
(build to a temp dir, diff against committed `dist/`, exit non-zero on drift).

## 7. The four concrete deltas (and how the generator resolves each)

### 7.1 Vendored pxcore path (the only hard one)

The vendored `pxcore` needs `PYTHONPATH=<plugin-root>/vendor`. Claude and Antigravity have a
plugin-root variable; **Codex has none and no `${VAR}` interpolation in `config.toml`.**

Resolution — a **launcher shim**, `src/bin/pxcore-mcp`, that needs no env var:

```sh
#!/usr/bin/env bash
DIR="$(cd "$(dirname "$0")/.." && pwd)"      # plugin root
exec env PYTHONPATH="$DIR/vendor" python3 -m pxcore_mcp "$@"
```

- **Claude:** keep `${CLAUDE_PLUGIN_ROOT}/vendor` in `.mcp.json` (works today) — shim optional.
- **Antigravity:** `mcp_config.json` uses `${PLUGIN_ROOT}/vendor` (documented to expand in MCP `env`).
- **Codex:** MCP `command` points at the shim by **absolute path written at install time** by
  `install.sh` (`codex mcp add pxcore -- "$PWD/bin/pxcore-mcp"`), because committed
  `config.toml` can't interpolate. The shim self-locates `vendor/`, so only the shim's own
  path must be absolute — no PYTHONPATH literal to maintain.

### 7.2 Skill naming / namespacing

Claude namespaces as `/evigauge:log`. Codex/Antigravity expose a **bare** `/log` or `$log`,
which can collide with other tools' skills. **Decision:** the canonical skill folders are
named `evigauge-instrument|secure|log|compress`. Claude's emitter maps them back under the
`evigauge:` plugin namespace; Codex/Antigravity keep the `evigauge-` prefix. So invocation is
`/evigauge:log` (Claude), `$evigauge-log` or `/evigauge-log` (Codex/Antigravity).

### 7.3 `argument-hint`

Only Claude has the field. Canonical `SKILL.md` keeps it, and **every skill body also
documents its arguments in prose** (our `log` skill already routes on `$ARGUMENTS`). The
Codex/Antigravity emitters **strip `argument-hint` + `when_to_use` + `user-invocable`** from
frontmatter (unknown fields fail Antigravity's strict manifest validation) and guarantee the
arg guidance lives in the body. Codex rich UI metadata (display name/icon) goes in the
generated sibling `agents/openai.yaml`.

### 7.4 Stop-hook contract

All three fire a `Stop` event, but the output contract differs. Shared logic lives in
`devlog_core.py` (decide: are there `enriched:false` entries? produce the nudge text). Thin
per-harness wrappers translate the result:

- **Claude:** current `devlog-stop.sh` behavior (reminder text; exit 0).
- **Codex:** must print valid JSON on exit 0. Emit `{"decision":"block","reason":"<nudge>"}`
  to re-prompt the agent to enrich; gate on `stop_hook_active` to avoid loops; `{}` otherwise.
- **Antigravity:** read stdin JSON, gate on `terminationReason == "NO_TOOL_CALL"` and not
  `continuationActive`; emit the continuation/nudge per the hooks schema.

**Fallback that preserves "everything usable":** the dev-log's *data capture* is the git
`post-commit` hook (harness-independent — it writes the commit node everywhere). The Stop
hook only adds the *auto-enrich nudge*. If any harness can't inject a follow-up prompt at
Stop (a verify item), the user still runs `/evigauge-log` once to enrich — the feature stays
fully functional, just not auto-prompted.

## 8. Cross-cutting details

- **Instruction files:** shared bodies say "your agent's instruction file
  (`CLAUDE.md` / `AGENTS.md` / `GEMINI.md`)" instead of `CLAUDE.md` only. The SDK's
  `audit` already scans all three, so `secure` needs only prose edits.
- **`compress` / pxcore proxy — FULL parity, incl. the proxy (user directive).** The pxcore
  **MCP tools** are MCP-native and port to all three unchanged. The pxcore **proxy** half is
  extended to all three host providers so `compress` is genuinely equal on every harness:
  - *Today:* proxy is Anthropic-only — `proxy.py` intercepts `POST /v1/messages`, forwards to
    `api.anthropic.com`, rewrites via `compress_anthropic`. pxcore has a `to_openai` image
    primitive but **no `compress_openai`**, and **no Gemini support at all** (no `to_gemini`,
    no `compress_gemini`).
  - *New work (in `evigauge-python-sdk` / pxcore):*
    1. **`compress_openai(body)`** — whole-request rewriter for OpenAI `chat/completions`
       (and `/responses`): dense system + history → `image_url` content parts (primitive
       exists), active turn kept as text. For **Codex / GPT**.
    2. **`to_gemini` + `compress_gemini(body)`** — new Gemini primitive (`inlineData` base64
       image parts) + whole-request rewriter over `contents[]`. For **Antigravity / Gemini**.
       (Heaviest piece — no Gemini code exists today.)
    3. **Multi-provider proxy** — route by endpoint: `/v1/messages`→Anthropic,
       `/v1/chat/completions`+`/responses`→OpenAI, `…:generateContent`→Gemini; upstream +
       base-url env selected per host (`PXCORE_UPSTREAM`, `OPENAI_BASE_URL` for Codex,
       Gemini endpoint for Antigravity).
    4. **Cache-stability care** — the Anthropic rewriter keeps the cached prefix byte-stable
       so prompt caching still engages; the OpenAI (auto prompt cache) and Gemini (context
       cache) rewrites must preserve the same property. Design + test item.
  - Ships as a new SDK/pxcore release, re-vendored into the plugin (`vendor/SDK_VERSION`
    bump + the existing CI drift-check), same as past pxcore updates.
- **Manifests:** generated from `src/plugin.meta.json`. Antigravity's is strict
  (`additionalProperties:false`) → emitter writes only known fields + `$schema`.
- **Rules:** Antigravity optionally gets a small always-on `rules/AGENTS.md` naming the
  Evigauge skills so the model surfaces them; not required for function.

## 9. Installers & distribution (v1)

Ship `dist/` in the repo; per-harness install:
- **Claude:** `/plugin marketplace add evigauge-org/evigauge-cli-plugin` (unchanged).
- **Codex — both surfaces must work (user directive):**
  - *Desktop app:* installed as a bundled plugin (`.codex-plugin/plugin.json` + `skills/` +
    `.mcp.json` + `hooks/hooks.json`). Codex's docs say lifecycle hooks apply to
    manually-installed desktop-app plugins, so the **Stop nudge must fire here** — this is an
    explicit smoke-test gate (install the plugin in the desktop app, finish a turn, confirm
    the dev-log nudge). If the bundled MCP path doesn't resolve the vendor dir in the desktop
    app, the shim (§7.1) + an install step covers it.
  - *CLI:* `codex plugin marketplace add evigauge-org/evigauge-cli-plugin --ref <tag>` →
    `/plugins`; plus `dist/codex/install.sh` for the non-plugin path (drop skills into
    `.agents/skills/`, `codex mcp add pxcore`, and — because plugin-bundled hooks may not fire
    under the CLI — drop `hooks.json` into `~/.codex/`). So the Stop nudge is covered on CLI
    whether or not plugin hooks fire there.
- **Antigravity:** `agy plugin install ./dist/antigravity` (validate `agy plugin validate --strict`).

External marketplace *listings* (OpenAI / Antigravity partner marketplaces) are a follow-up.

## 10. Decisions made (my calls — flag if you disagree)

1. Generator is **stdlib Python** (`build/build.py`), matching the repo's CI tooling.
2. Canonical skill folders named **`evigauge-*`** to avoid bare-name collisions on
   Codex/Antigravity (§7.2).
3. **`compress` proxy is extended to all three providers** (Anthropic + OpenAI/GPT +
   Gemini) so `compress` has full parity, not just the MCP tools (§8) — per user directive.
   This adds real pxcore work in `evigauge-python-sdk` + a new SDK release.
4. **v1 ships in-repo + install commands**; no external marketplace submission yet (§2, §9).
5. Codex MCP registered **at install time** via the shim's absolute path (§7.1).

## 11. Left to the builder / verify at implementation time

Consolidated from both research passes:
1. **Codex Stop hook on BOTH surfaces (gate, not just a note):** confirm the bundled plugin
   hook fires in the **desktop app** (dedicated smoke test), AND that the `~/.codex/hooks.json`
   fallback covers the **CLI** if plugin hooks don't fire there. Ship both; test both.
2. **`${PLUGIN_ROOT}` literal token/casing** on the target Antigravity build.
3. **Antigravity skill arg behavior** (no `argument-hint`) — confirm body-documented args suffice.
4. Whether a **plugin-bundled `mcp_config.json`/`.mcp.json` resolves paths relative to the
   plugin root** on each tool (affects whether the shim's absolute-path step is needed).
5. **Codex vs Antigravity 2.0 vs IDE** plugin parity — smoke-test the exact target builds.
6. Exact **`plugin.json` required fields** for Codex (`.codex-plugin`) and Antigravity.
7. Pin and record **CLI versions** tested (`codex --version`, Antigravity build).
8. **pxcore proxy GPT + Gemini (now in scope):** confirm Codex can be pointed at the proxy
   (user-level `openai_base_url` / model-provider config — project config can't override it)
   and that Antigravity/Gemini can be fronted; verify GPT and Gemini vision-context injection
   actually reduces billed input tokens and that prompt/context caching still engages.

## 12. Testing

- CI: `python build/build.py --check` (drift) + existing vendored-pxcore drift-check +
  manifest JSON validity for all three + `agy plugin validate --strict dist/antigravity`.
- Manual smoke test per harness: install, list skills, call a `pxcore` MCP tool, run
  `/evigauge-log init` → commit → confirm the Stop nudge, run one skill end-to-end.
- **Codex: test BOTH the desktop app (bundled-plugin Stop hook) and the CLI** (`~/.codex/`
  hooks fallback).
- **`compress` proxy per provider:** proxy a real GPT (Codex) and Gemini (Antigravity) call,
  assert the rewritten request is accepted, the response is unchanged, billed input tokens
  drop, and caching still engages. pxcore unit tests for `compress_openai` / `compress_gemini`.
