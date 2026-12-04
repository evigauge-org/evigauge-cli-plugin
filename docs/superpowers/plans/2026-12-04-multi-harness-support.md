# Multi-harness Plugin Support Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Evigauge plugin — four skills, the `pxcore` MCP tools, and the dev-log auto-nudge — fully usable on Claude Code, OpenAI Codex CLI, and Google Antigravity, from one canonical source + a generator.

**Architecture:** A hand-edited `src/` tree in `evigauge-cli-plugin` holds neutral skill bodies, one MCP spec, and shared hook logic. A stdlib-Python generator (`build/build.py`) emits `dist/{claude,codex,antigravity}`, each with that harness's manifest, MCP config, hook wiring, and skills. A CI drift-check fails if committed `dist/` ≠ a fresh build. Full `compress` parity requires extending pxcore's proxy (in `evigauge-python-sdk`) from Anthropic-only to Anthropic + OpenAI + Gemini, released and re-vendored.

**Tech Stack:** Python (stdlib; pytest), Markdown skills, JSON/TOML manifests, bash shim + hooks. Two repos: `evigauge-python-sdk` (pxcore proxy) and `evigauge-cli-plugin` (generator + distributions).

**Spec:** `evigauge-cli-plugin/docs/superpowers/specs/2026-12-04-multi-harness-support-design.md`

## Global Constraints

- Skill folder names: `evigauge-instrument`, `evigauge-secure`, `evigauge-log`, `evigauge-compress` (bare-name collision guard on Codex/Antigravity).
- `dist/` is generated only; never hand-edited. The generator is the sole writer.
- Antigravity manifest is strict (`additionalProperties:false`) — emit only documented fields + `$schema: https://antigravity.google/schemas/v1/plugin.json`.
- Codex/Antigravity SKILL.md frontmatter: **only** `name` + `description`. Strip `when_to_use`, `argument-hint`, `user-invocable`.
- Shared skill bodies must contain no Claude-only tokens (`Claude Code`, `/evigauge:`, `${CLAUDE_PLUGIN_ROOT}`, `CLAUDE.md`-only) — those are injected/rewritten per target.
- pxcore proxy rewrites must keep the cacheable prefix byte-stable (Anthropic prompt cache, OpenAI auto prompt cache, Gemini context cache).
- Plugin generator and SDK changes are stdlib-only; no new runtime deps.
- Dev-log data capture (git `post-commit` hook) stays harness-independent and unchanged.

## Review Focus

- **Claude-only token leak:** a skill body or manifest in `dist/codex` or `dist/antigravity` still contains "Claude Code", "/evigauge:", or `${CLAUDE_PLUGIN_ROOT}`. → Task 6 test: grep emitted Codex/Antigravity trees for forbidden tokens, assert none.
- **Strict manifest rejection:** emitted Antigravity `plugin.json` or SKILL.md carries an unknown field. → Task 8 test: assert emitted frontmatter keys ⊆ {name, description} and manifest keys ⊆ allowed set.
- **Codex vendor path unresolved:** pxcore MCP can't import because PYTHONPATH isn't interpolated. → Task 5 test: run the shim from a relocated copy, assert `pxcore_mcp` imports and the vendor dir is on the path.
- **Stop-hook malformed / infinite loop:** Codex wrapper prints non-JSON on exit 0, or re-prompts when `stop_hook_active` is already set. → Task 9 tests: assert valid JSON on exit 0 and a no-op (`{}`) when `stop_hook_active` is true.
- **Proxy breaks the request/cache:** a compressed OpenAI/Gemini body is rejected by the provider, changes the response, or shifts the cacheable prefix. → Tasks 1–2 tests: rewritten body is schema-valid, active turn stays text, and the leading cacheable segment is byte-identical to the uncompressed prefix.

---

## Phase 1 — pxcore proxy parity (repo: `evigauge-python-sdk`)

### Task 1: `compress_openai()` — OpenAI request compressor

**Files:**
- Modify: `evigauge-python-sdk/pxcore/integrations.py`
- Test: `evigauge-python-sdk/tests/test_compress_openai.py`

**Interfaces:**
- Consumes: existing `to_openai(text, profile, *, ...)` block→content-parts helper.
- Produces: `compress_openai(body: dict, *, model: str | None = None, image_system: bool = True, image_history: bool = True) -> dict` — mirrors `compress_anthropic`'s signature/semantics for an OpenAI `chat/completions` body (`messages[]`).

- [ ] **Step 1: Write failing tests** in `test_compress_openai.py`:
  - `test_system_and_history_become_image_parts`: a body with a long system message + prior turns → those messages' `content` become `image_url` parts; assert at least one `{"type":"image_url"}` part exists.
  - `test_active_turn_stays_text`: the final user message stays plain text (no image part).
  - `test_cacheable_prefix_stable`: the serialized leading segment (system block) is byte-identical across two calls with the same input (determinism / cache stability).
  - `test_non_message_fields_preserved`: `model`, `tools`, `temperature` pass through unchanged.
- [ ] **Step 2: Run** `pytest tests/test_compress_openai.py -v` → FAIL (function undefined).
- [ ] **Step 3: Implement `compress_openai`** in `integrations.py`, reusing `to_openai` per block; keep the final user turn as text; leave unknown top-level keys untouched.
- [ ] **Step 4: Run** the tests → PASS.
- [ ] **Step 5: Export** `compress_openai` from `pxcore/__init__.py` (add to `__all__` + lazy `__getattr__` list alongside `compress_anthropic`).
- [ ] **Step 6: Commit** (`feat(pxcore): compress_openai request rewriter`).

### Task 2: `to_gemini()` + `compress_gemini()` — Gemini support (net-new)

**Files:**
- Modify: `evigauge-python-sdk/pxcore/integrations.py`
- Test: `evigauge-python-sdk/tests/test_compress_gemini.py`

**Interfaces:**
- Produces:
  - `to_gemini(text: str, profile: ModelProfile, *, as_image: bool) -> dict` — one block → a Gemini `part`: either `{"inlineData": {"mimeType": "image/png", "data": "<base64>"}}` or `{"text": ...}`.
  - `compress_gemini(body: dict, *, model: str | None = None, image_system: bool = True, image_history: bool = True) -> dict` — rewrites a `generateContent` body (`contents[]`, `systemInstruction`).

- [ ] **Step 1: Write failing tests** in `test_compress_gemini.py`:
  - `test_system_instruction_imaged`: `systemInstruction.parts` long text → an `inlineData` part.
  - `test_history_contents_imaged`: prior `contents[]` turns → `inlineData` parts; roles preserved.
  - `test_active_turn_stays_text`: last `contents[]` entry stays `{"text": ...}`.
  - `test_inlinedata_is_valid_base64_png`: the emitted `data` decodes as base64 and begins with the PNG signature.
  - `test_cacheable_prefix_stable`: deterministic serialization of the leading imaged segment.
- [ ] **Step 2: Run** `pytest tests/test_compress_gemini.py -v` → FAIL.
- [ ] **Step 3: Implement `to_gemini`** (render via the same image path `to_openai`/`to_anthropic` use; emit `inlineData` base64) **and `compress_gemini`** over `contents[]` + `systemInstruction`.
- [ ] **Step 4: Run** tests → PASS.
- [ ] **Step 5: Export** `to_gemini`, `compress_gemini` from `pxcore/__init__.py`.
- [ ] **Step 6: Commit** (`feat(pxcore): Gemini inlineData compression`).

### Task 3: Multi-provider proxy

**Files:**
- Modify: `evigauge-python-sdk/pxcore_proxy/proxy.py`, `evigauge-python-sdk/pxcore_proxy/rewrite.py`, `evigauge-python-sdk/pxcore_proxy/__main__.py`
- Test: `evigauge-python-sdk/tests/test_proxy_routing.py`

**Interfaces:**
- Consumes: `compress_anthropic`, `compress_openai`, `compress_gemini`.
- Produces: `rewrite_for_path(path: str, body: dict, **opts) -> dict` in `rewrite.py` — selects the compressor by endpoint. Proxy env: `PXCORE_PROVIDER` ∈ {`anthropic`,`openai`,`gemini`} (default `anthropic`, back-compat) picks the default upstream; `PXCORE_UPSTREAM` still overrides.

- [ ] **Step 1: Write failing tests** in `test_proxy_routing.py`:
  - `test_route_messages_uses_anthropic`: path ending `/v1/messages` → `compress_anthropic` path.
  - `test_route_chat_completions_uses_openai`: `/v1/chat/completions` (and `/responses`) → `compress_openai`.
  - `test_route_generatecontent_uses_gemini`: path containing `:generateContent` → `compress_gemini`.
  - `test_unknown_path_passthrough`: other paths forward the body unchanged.
  - `test_default_upstream_per_provider`: `PXCORE_PROVIDER=openai` with no `PXCORE_UPSTREAM` → OpenAI default upstream.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `rewrite_for_path` in `rewrite.py`; in `proxy.py` match the three endpoint families, call `rewrite_for_path`, forward to the resolved upstream (preserve current streaming + header passthrough); add `PXCORE_PROVIDER` → default-upstream map; update `__main__.py` help text for the three providers.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** (`feat(pxcore-proxy): route OpenAI/Gemini/Anthropic by endpoint`).

### Task 4: SDK release + re-vendor into the plugin

**Files:**
- Modify: `evigauge-python-sdk/pyproject.toml` (version bump), tag.
- Modify: `evigauge-cli-plugin/vendor/SDK_VERSION`, `evigauge-cli-plugin/vendor/pxcore/**`, `evigauge-cli-plugin/vendor/pxcore_mcp/**` (re-vendor from the published wheel).

**Interfaces:**
- Produces: a published `evigauge-trace` alpha whose `pxcore` includes Tasks 1–3; the plugin's vendored copy matches `SDK_VERSION`.

- [ ] **Step 1:** Bump `pyproject.toml` version (next alpha); run the SDK test suite; commit; push; tag `vX`; confirm PyPI Trusted-Publishing release succeeds.
- [ ] **Step 2:** Re-vendor: copy `pxcore` + `pxcore_mcp` from the published wheel into `vendor/`, set `vendor/SDK_VERSION` to the new version.
- [ ] **Step 3:** Run the plugin's existing vendored-pxcore drift-check → PASS.
- [ ] **Step 4: Commit** in the plugin repo (`chore(vendor): pxcore <version> with multi-provider compression`).

---

## Phase 2 — Canonical source + generator (repo: `evigauge-cli-plugin`)

### Task 5: Carve the canonical `src/` tree + the launcher shim

**Files:**
- Create: `src/plugin.meta.json`, `src/mcp/servers.json`, `src/bin/pxcore-mcp`, `src/hooks/spec.json`
- Move: `skills/{compress,instrument,log,secure}` → `src/skills/evigauge-{compress,instrument,log,secure}` (bodies + `templates/`)
- Test: `tests/test_shim.py`, `tests/test_src_layout.py`

**Interfaces:**
- Produces: `src/plugin.meta.json` = `{name, displayName, description, version, author, homepage, license}` (single source of manifest truth). `src/mcp/servers.json` = one neutral entry `{name:"pxcore", command:"python3", module:"pxcore_mcp", vendor:"vendor"}`. `src/bin/pxcore-mcp` = self-locating bash shim (`DIR=$(cd "$(dirname "$0")/.." && pwd); exec env PYTHONPATH="$DIR/vendor" python3 -m pxcore_mcp "$@"`).

- [ ] **Step 1: Write failing tests:**
  - `test_shim.py::test_shim_resolves_vendor_when_relocated`: copy `src/bin/pxcore-mcp` + a fake `vendor/` to a temp dir, run with `--print-pythonpath` (shim supports a debug flag), assert the temp `vendor` is on `PYTHONPATH`.
  - `test_src_layout.py::test_skill_dirs_prefixed`: assert the four skill dirs under `src/skills/` are `evigauge-*` and each has a `SKILL.md`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3:** Create the shim (with a `--print-pythonpath` debug branch), `plugin.meta.json`, `mcp/servers.json`, `hooks/spec.json`; move the four skill dirs under `src/skills/` with the `evigauge-` prefix.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** (`refactor: canonical src/ tree + pxcore launcher shim`).

### Task 6: Generator core + Claude emitter (regression gate)

**Files:**
- Create: `build/build.py`, `build/targets/__init__.py`, `build/targets/claude.py`, `build/neutralize.py`
- Test: `tests/test_build_claude.py`, `tests/test_neutralize.py`

**Interfaces:**
- Consumes: `src/` (Task 5).
- Produces:
  - `build.py` CLI: `python build/build.py [build|--check]`, writing `dist/<target>/`.
  - `neutralize.py`: `neutralize_body(md: str, target: str) -> str` (rewrites `${CLAUDE_PLUGIN_ROOT}`, `/evigauge:<n>`, "Claude Code", `CLAUDE.md`-only per target) and `frontmatter_for(target: str, fm: dict) -> dict` (keeps allowed keys per target).
  - `claude.py`: `emit(src, dist_dir)` producing `.claude-plugin/plugin.json`, `skills/` (Claude namespacing), `.mcp.json` (`${CLAUDE_PLUGIN_ROOT}/vendor`), `hooks/`.

- [ ] **Step 1: Write failing tests:**
  - `test_neutralize.py::test_strips_claude_tokens_for_codex`: `neutralize_body(body,"codex")` contains no `Claude Code`/`/evigauge:`/`${CLAUDE_PLUGIN_ROOT}`.
  - `test_neutralize.py::test_claude_target_keeps_namespace`: `"claude"` target keeps `/evigauge:` form.
  - `test_build_claude.py::test_claude_dist_matches_current_plugin`: after `build`, `dist/claude` contains `.claude-plugin/plugin.json`, four `skills/evigauge-*`, `.mcp.json` with the `${CLAUDE_PLUGIN_ROOT}` PYTHONPATH, `hooks/hooks.json` with a `Stop` entry.
  - `test_build_claude.py::test_check_mode_detects_drift`: mutate a file in `dist/claude`, `--check` exits non-zero.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `neutralize.py`, the generator core (discover `src/`, copy templates, write per-target files), and the Claude emitter.
- [ ] **Step 4: Run** → PASS; then `python build/build.py build` and manually diff `dist/claude` against the pre-refactor plugin to confirm behavioral equivalence.
- [ ] **Step 5: Commit** (`feat(build): generator core + Claude distribution`).

### Task 7: Codex emitter

**Files:**
- Create: `build/targets/codex.py`, `dist/codex/install.sh` (emitted), templates for `agents/openai.yaml` + `marketplace.json`
- Test: `tests/test_build_codex.py`

**Interfaces:**
- Consumes: `neutralize.py`, `src/`.
- Produces: `codex.py::emit(src, dist_dir)` → `.codex-plugin/plugin.json`, `.agents/skills/evigauge-*/SKILL.md` (+ sibling `agents/openai.yaml`, template assets), `.mcp.json` (pxcore via the shim), `hooks/hooks.json` (Codex Stop wrapper), `.agents/plugins/marketplace.json`, and `install.sh` (writes absolute shim path via `codex mcp add`, drops `hooks.json` into `~/.codex/`, copies skills to `.agents/skills/`).

- [ ] **Step 1: Write failing tests:**
  - `test_skill_frontmatter_name_desc_only`: every emitted SKILL.md frontmatter has exactly `name`,`description`.
  - `test_args_documented_in_body`: each skill body mentions its arguments (e.g. the `log` body contains `init`/`query`) since `argument-hint` is dropped.
  - `test_mcp_uses_shim`: emitted `.mcp.json` command path ends with `bin/pxcore-mcp`.
  - `test_install_sh_registers_mcp_and_hooks`: `install.sh` contains `codex mcp add pxcore` and a copy of `hooks.json` into `~/.codex/`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `codex.py` + the emitted `install.sh` + `agents/openai.yaml` (display name/icon) + `marketplace.json`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** (`feat(build): Codex distribution (desktop plugin + CLI install)`).

### Task 8: Antigravity emitter

**Files:**
- Create: `build/targets/antigravity.py`
- Test: `tests/test_build_antigravity.py`

**Interfaces:**
- Consumes: `neutralize.py`, `src/`.
- Produces: `antigravity.py::emit(src, dist_dir)` → root `plugin.json` (strict fields + `$schema`), `.agents/skills/evigauge-*/SKILL.md` (+ assets under `resources/`), `mcp_config.json` (`${PLUGIN_ROOT}/vendor`), `hooks.json` (Antigravity Stop wrapper), `rules/AGENTS.md` (always-on skill-surfacing rule).

- [ ] **Step 1: Write failing tests:**
  - `test_manifest_strict_fields_only`: emitted `plugin.json` keys ⊆ {`$schema`,`name`,`displayName`,`description`,`version`,`author`,`homepage`,`license`,`skills`} and `name` matches `^[a-z0-9]+(-[a-z0-9]+)*$`.
  - `test_mcp_uses_plugin_root_var`: `mcp_config.json` env PYTHONPATH == `${PLUGIN_ROOT}/vendor`.
  - `test_hooks_has_stop`: `hooks.json` has a `Stop` handler referencing the Antigravity wrapper.
  - `test_no_argument_hint_frontmatter`: (shared with Codex rule) no `argument-hint`/`when_to_use` keys.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `antigravity.py`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** (`feat(build): Antigravity distribution`).

### Task 9: Stop-hook core + per-harness wrappers

**Files:**
- Create: `src/hooks/devlog_core.py`, `src/hooks/wrappers/{claude.sh,codex.py,antigravity.py}`
- Modify: emitters (Tasks 6–8) to place the right wrapper
- Test: `tests/test_devlog_hook.py`

**Interfaces:**
- Consumes: the existing dev-log entry format (`.evigauge/devlog/entries/*.md`, `enriched: false`).
- Produces: `devlog_core.py::pending_nudge(repo_root: str) -> str | None` (returns nudge text if any `enriched:false` entries exist, else `None`). Wrappers call it and translate:
  - Claude wrapper: print reminder text, exit 0 (current behavior).
  - Codex wrapper: read stdin JSON; if `stop_hook_active` → print `{}` exit 0; elif `pending_nudge` → print `{"decision":"block","reason":<nudge>}`; else `{}`.
  - Antigravity wrapper: read stdin JSON; nudge only when `terminationReason=="NO_TOOL_CALL"` and not `continuationActive`.

- [ ] **Step 1: Write failing tests:**
  - `test_pending_nudge_detects_unenriched`: temp repo with one `enriched:false` entry → non-None; all enriched → None.
  - `test_codex_wrapper_valid_json`: feeding a stop payload yields parseable JSON on exit 0.
  - `test_codex_wrapper_noop_when_active`: `stop_hook_active:true` → `{}` (no re-prompt).
  - `test_antigravity_wrapper_gates_on_termination`: `terminationReason!="NO_TOOL_CALL"` → no nudge.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `devlog_core.py` + the three wrappers; wire each emitter to copy its wrapper and point `hooks.json` at it.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** (`feat(hooks): shared dev-log nudge + per-harness Stop wrappers`).

### Task 10: CI drift-check + manifest validation + content generalization sweep

**Files:**
- Create: `.github/workflows/` step (extend existing CI), `tests/test_content_neutral.py`
- Modify: `src/skills/**/SKILL.md` + `templates/devlog-README.md` (replace residual "Claude Code"/`CLAUDE.md`-only prose with neutral wording)
- Test: `tests/test_content_neutral.py`

**Interfaces:**
- Produces: a CI job running `python build/build.py --check`, all three manifest JSON validations, and (if available) `agy plugin validate --strict dist/antigravity`.

- [ ] **Step 1: Write failing test** `test_content_neutral.py::test_src_bodies_have_no_claude_only_tokens`: scan `src/skills/**` for `Claude Code` / `/evigauge:` used as the *only* invocation form (allow the neutral "your agent" phrasing) — assert the source is already harness-neutral so neutralization is purely additive.
- [ ] **Step 2: Run** → FAIL (current bodies say "Claude Code").
- [ ] **Step 3:** Edit the source bodies to neutral wording; keep Claude specifics injected by the emitter only.
- [ ] **Step 4: Run** → PASS; add the CI workflow steps (`build --check`, JSON validation, `agy validate` guarded by availability).
- [ ] **Step 5: Commit** (`ci: multi-harness drift-check + neutral source bodies`).

### Task 11: Docs + README

**Files:**
- Modify: `README.md`, `docs/USING-THE-PLUGIN.md`
- Create: `docs/INSTALL-codex.md`, `docs/INSTALL-antigravity.md`

- [ ] **Step 1:** Rewrite README install section for all three harnesses (Claude marketplace, `codex plugin marketplace add` + desktop `/plugins`, `agy plugin install`); document `compress` proxy per provider (`PXCORE_PROVIDER`, base-url env per host); note the dev-log works on all three.
- [ ] **Step 2:** Add the two per-harness install docs.
- [ ] **Step 3: Commit** (`docs: multi-harness install + compress proxy per provider`).

---

## Notes for the executor

- **Order:** Phase 1 (Tasks 1→4) must land and release before Phase 2 consumes the re-vendored pxcore. Within Phase 2, Task 5 → Task 6 (core) → Tasks 7/8 (parallelizable) → Task 9 (wires into emitters) → Tasks 10/11.
- **Manual smoke tests (not automatable here)** per the spec §12: install on each harness, call a `pxcore` tool, `/evigauge-log init` → commit → confirm the Stop nudge (Codex: both desktop app and CLI), run one skill end-to-end, and proxy a real GPT and Gemini call asserting billed-token drop with caching intact.
