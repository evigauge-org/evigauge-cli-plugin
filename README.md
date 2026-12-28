# Evigauge — coding-CLI plugin

An agentic plugin that wires any project into **Evigauge observability** correctly.
Install it into your coding CLI — **Claude Code, OpenAI Codex CLI, or Google
Antigravity** — then invoke the `instrument` skill: it detects your stack, picks the
right integration route, writes the code and env, and **verifies a span lands with
zero dead-letters** before it calls the job done.

It is *packaged expertise*, not a code generator: the plugin gives your CLI the
Evigauge integration decision tree, the exact wire contract, and every silent
dead-letter trap, and the CLI's agent instruments your actual code from it.

**One plugin, three harnesses.** The skills, the pxcore MCP tools, and the dev-log
auto-nudge work identically on all three. Only the invocation differs:

| Harness | Invoke a skill | Install |
|---|---|---|
| Claude Code | `/evigauge:instrument` | `/plugin marketplace add evigauge-org/evigauge-cli-plugin` |
| OpenAI Codex CLI | `$evigauge-instrument` (or the `/skills` picker) | [`INSTALL-codex.md`](INSTALL-codex.md) |
| Google Antigravity | `/evigauge-instrument` (or model-decided) | [`INSTALL-antigravity.md`](INSTALL-antigravity.md) |

Examples below use the Claude Code form; substitute your harness's form from the table.

## What it does

- **Detects** the stack: Python, Next.js, generic Node/TS, React (browser),
  React Native.
- **Picks and explains** the route:
  - Python greenfield → the `evigauge-trace` SDK (`transport="direct"`).
  - Python already on OpenTelemetry → native OTLP/JSON.
  - Next.js / Node → native OTLP/JSON (there is **no** `@evigauge/trace` npm
    package; JS uses standard OpenTelemetry JS + the bundled attribute kit).
  - Anything with an HTTP client → direct HTTP.
  - Already calling an **OpenAI-compatible** API and want tracing without touching
    code → the **AI Gateway**: point the client's base URL at
    `https://gateway.evigauge.ai/v1` (works with LangChain / LiteLLM / OpenRouter /
    Next.js / the OpenAI & Anthropic SDKs). No tracing SDK.
  - Browser React / React Native → **refuses the client path** and routes through
    a server, so your API key never ships in a client bundle.

Each project holds **one application** — the plugin names the app
(`init(app=…)` / `x-evigauge-app` / `service.namespace`) so a second app on the
same project is caught rather than silently mixed in.
- **Installs** the dependency, pinned correctly (`--pre`, `evigauge-trace>=0.1.0a13`).
- **Instruments** your code and enriches spans with the `evigauge.*` intelligence
  attributes (sources, decision, reasoning, query/outcome text).
- **Renders prompts so they can be versioned** — on an LLM span, `evigauge.query_text`
  *is the prompt*. The plugin knows to render it with role headers rather than
  space-joining the messages, which is the difference between one prompt with a
  version history and thousands of one-call rows in your Prompts page.
- **Writes** canonical env placeholders into `.env.example` (never real secrets).
- **Verifies** one span lands with zero dead-letters.

## Evigauge MCP: let your agent read Evigauge and fix the code

Ask your agent: *"Check Evigauge and fix the top problems in this project."* It reads the errors, savings,
optimization signals, traces and engine outputs from your dashboard, finds the code and makes the fix. No
screenshots. The server is read only.

The plugin already includes it. Log in once; your browser opens, you pick a workspace and approve:

| Tool | Log in | Without the plugin, add it first |
|---|---|---|
| Claude Code | `/mcp`, pick **evigauge**, Authenticate | `claude mcp add --transport http evigauge https://mcp.evigauge.ai`, then `claude mcp login evigauge` |
| Codex | `codex mcp login evigauge` | `codex mcp add evigauge --url https://mcp.evigauge.ai` |
| Antigravity (not tested yet) | `/mcp`, pick **evigauge**, Authenticate | `agy mcp add --type http evigauge https://mcp.evigauge.ai` |
| Agents on a server | No login: send an Evigauge API key | `https://mcp.evigauge.ai` with the header `x-evigauge-api-key` |

The login acts as you, with your role and projects, and lasts 90 days.

| Tool | What your agent gets |
|---|---|
| `get_findings` | What to fix, most urgent first, with evidence and how to fix it |
| `search_traces`, `get_trace` | Runs, and one run step by step with errors and cost |
| `get_trace_analysis` | Decomposition, decision trace, sources, reliability and savings for a run |
| `get_fleet`, `get_usage`, `get_evals`, `get_prompts`, `get_policy_flags`, `list_projects` | What those dashboard pages show |

**Text from your users.** Traces hold text typed by your app's users, and it could contain instructions aimed at your
agent. Findings, search and traces leave it out unless the agent asks for it; engine outputs and policy flags quote it.
Every answer is marked as data, not instructions. Review what your agent changes, and remember that what it reads goes
to your agent's model provider.

## Ship Check — the PR gate that comes with it

Once your prompts are traced, `evigauge shipcheck` (ships in `evigauge-trace`) checks a
prompt / model / config change **before it merges**. It makes **no LLM call** and
never re-runs your agent — it compares the candidate against the traces you already
sent and does arithmetic:

- token / cost-per-call / cost-per-month delta at your **measured** volume,
- **prompt-cache safety** — did the edit push per-call content into the cacheable
  prefix (which silently makes every call pay full price),
- structure regressions — examples removed, output format dropped,
- and a second, fully **local** gate that flags `CLAUDE.md`, `.claude/`,
  `.cursorrules` or an MCP config **shipping inside your production artifact**.

```bash
pip install "evigauge-trace[shipcheck]"
evigauge shipcheck            # exit 1 = the policy failed; 2 = the check could not run
```

Set `evigauge.prompt_id` on your LLM spans (the plugin will offer to) so the gate can
match a changed prompt to its baseline exactly.

## Agent map & security audit — for the agentic projects this plugin instruments

The projects this plugin targets — apps with MCP servers, subagents, tools, and
hooks — are exactly the ones with an agent-security attack surface. `evigauge audit`
(ships in `evigauge-trace`, and runs automatically as a third gate of `evigauge
shipcheck`) maps that whole system and audits it against the NSA's *Model Context
Protocol: Security Design Considerations*. It is **100% local and zero-egress: no
network call, no LLM, and nothing it finds ever leaves your machine** — a
vulnerability report must not itself disclose the vulnerability.

```bash
evigauge audit --map agentmap.html    # writes a self-contained, offline HTML map
```

It draws your agents / servers / tools / hooks as an interactive map coloured by
trust zone (a **red edge is a private→internet path**), and flags: poisoned tool
descriptions (incl. **hidden-unicode** injection), cleartext credentials (shape
only, never the value), **unpinned `npx -y` / `uvx` servers** that run arbitrary
code on boot, shell-spawning servers, tool-name collisions, and **exfiltration
paths** where a secret can reach an external endpoint. Its headline is a committed
`.evigauge/agentmap.lock`: a trusted server silently changing its tools — the
"rug-pull" — becomes a reviewable **diff in your PR**. When run inside `evigauge
shipcheck`, the PR comment gets the verdict and finding *categories* only; the
evidence stays local, never posted.

## `/evigauge:secure` — prompt-injection hardening, under human review

The same audit checks whether **every system instruction** in the project is
defenseless against injection arriving at runtime — and names the injection **type**
and the exact **mitigation** for each gap. `/evigauge:secure` runs it, reads the local
report, and walks you through the findings:

- **Covers every instruction:** `CLAUDE.md`/`AGENTS.md`/`.cursorrules`, `.claude/agents`,
  skills, in-code `system=`/`SYSTEM_PROMPT` literals, and your `prompts:` files — read
  locally, sent nowhere. Non-literal prompts are counted and named, never faked.
- **Applicability-gated:** a well-hardened prompt produces **zero findings** (correct,
  not a miss). A secret sitting in a prompt is the one hard FAIL — reported by shape and
  location, **never** its value.
- **Human-in-the-loop:** it shows you each finding — injection type, citation
  (OWASP LLM01 / NIST AI 100-2e2025 / MITRE ATLAS / NSA-CISA), and the proposed fix
  (spotlighting/delimiters, an indirect-injection clause, an instruction hierarchy,
  scoped authority, output constraints) — and writes the change **only after you say
  yes.** A secret is flagged with a rotate-your-key warning, never auto-edited.

```
/evigauge:secure                 # audit, then apply mitigations you approve
/evigauge:secure audit only      # report the findings, change nothing
```

Enforce it on every PR via the `audit.injection` policy block in `.evigauge/shipcheck.yml`
(`mode: warn` by default; `mode: fail` returns exit 1 and blocks the push). Like the map
audit, it is **100% local and zero-egress** — the full report is an attacker's roadmap,
so it never leaves your machine.

## `/evigauge:investigate` — agent security and policy-failure analysis, under human review

Finds how your agent actually misbehaves: policy violations, business-logic abuse,
privilege escalation and tool misuse, from your **eval rollouts and production traces**.
`/evigauge:investigate` pulls them from your own tenant with `evigauge analyze`, has
**your own agent** classify each rollout against a taxonomy mapped to NIST AI RMF / SP
800-53, MITRE ATLAS, OWASP LLM Top 10 / ASVS, CIS Controls and your own policies,
discovers recurring abuse patterns, and turns them into repo-committed Python detectors
that re-run with zero LLM.

- **Zero internal LLM, zero evidence egress:** reasoning is your agent's; the CLI is
  deterministic and local; findings and the report stay on your machine. Trace text does
  reach the model provider behind your own agent (disclosed up front). Needs
  `capture_text` ON.
- **Human-in-the-loop:** no detector, policy or CI file is written into your repo until
  you say yes.

```
/evigauge:investigate                       # pull, classify, propose detectors, report
/evigauge:investigate report only           # analyze and report, write nothing to the repo
```

## `/evigauge:cowork` — milestone orchestrator across your coding agents

Runs a local loop on each milestone (manual, git or file-watch): audit the project,
**your own agent** selects the tasks from a printed prompt, the work is routed and
dispatched to Claude Code, Codex or Antigravity, and the append-only iteration log feeds
each agent the items it missed so it rectifies them on the next cycle. It drives the
`evigauge cowork` CLI (`init | run | status | daemon`).

- **Zero internal LLM, zero evidence egress:** planning is your agent's; the engine and
  daemon are local; the daemon is loopback-only and token-authed. Trace text does reach
  the model provider behind your own agent (disclosed up front).
- **Human-in-the-loop by default:** `--mode hitl` is the default; auto mode is an
  explicit opt-in. Nothing is written into your repo until you say yes.

```
/evigauge:cowork                 # init if needed, then run a milestone cycle
/evigauge:cowork status          # show the iteration count
```

## pxcore token compression — bundled MCP tools

The plugin bundles **pxcore** (pure stdlib, under `vendor/`) and registers an MCP server, so
four token-saving tools are available in every harness: `pxcore_read`, `pxcore_run`,
`pxcore_grep`, `pxcore_view`. They render **dense, reference** output (large file reads,
command output, logs) as an image the model reads with its **native vision** — cutting input
tokens — while keeping anything the model must reproduce verbatim (ids, paths, hashes, code
you edit) as text. Deterministic, **no LLM in the compression path**, and **nothing it
processes leaves the machine**.

Run `/evigauge:compress` to set it up. **Two honest gates before it actually compresses** (until
then it safely returns text):

1. **Calibrate the active model.** The shipped Fable-5 profile is *provisional* — it images
   nothing until a real calibration run measures how reliably the model reads imaged text.
   Imaging is default-off per model and *earned* by calibration.
2. **Confirm image passthrough** — verify an image returned by an MCP tool reaches the model
   as image tokens, not flattened text (one-time check).

For bigger savings (the system prompt + history, which an MCP tool can't reach), run the
separate **`pxcore-proxy`** CLI and point your harness's LLM traffic through it — see
`/evigauge:compress proxy`. The proxy is **provider-aware**: it compresses **Anthropic,
OpenAI, and Gemini** request shapes (routed by request path, or pinned with
`PXCORE_PROVIDER`), so point Claude Code at it with `ANTHROPIC_BASE_URL`, an OpenAI-SDK
client with `OPENAI_BASE_URL`, or a Gemini client at its base URL. It is a standalone CLI
(needs `httpx`), not part of this plugin's MCP bundle.

## Install

**Claude Code:**

```
/plugin marketplace add evigauge-org/evigauge-cli-plugin
/plugin install evigauge@evigauge
```

The marketplace entry points at the generated `dist/claude/` plugin. **Local checkout:**
`/plugin marketplace add ./evigauge-cli-plugin`, then the same `/plugin install`.

**OpenAI Codex CLI:** see [`INSTALL-codex.md`](INSTALL-codex.md) — marketplace add, or
`dist/codex/install.sh` for the per-project / CLI path (including the `~/.codex` Stop-hook
fallback for harnesses that fire plugin hooks only in the desktop app).

**Google Antigravity:** see [`INSTALL-antigravity.md`](INSTALL-antigravity.md) —
`agy plugin install ./dist/antigravity`.

## Use

```
/evigauge:instrument
/evigauge:instrument use direct http
/evigauge:instrument attribute per end user
```
Fill in the values the plugin writes into `.env.example`
(`EVIGAUGE_ORG_ID`, `EVIGAUGE_WORKSPACE_ID`, `EVIGAUGE_PROJECT_ID`, `EVIGAUGE_API_KEY`,
`EVIGAUGE_INGEST_URL`), then re-run the verify step.

## The one rule that breaks everything if ignored

OpenTelemetry span attributes hold only primitives. **Never send a nested
object/dict as an attribute value.** Compound Evigauge fields
(`evigauge.sources`, `evigauge.decision`, …) are sent as `json.dumps` /
`JSON.stringify` **strings**; `query_text`/`outcome_text` are plain strings. A
nested blob or an unknown `evigauge.*` key silently dead-letters the whole span
(HTTP 202, then gone). The skill encodes this so the agent can't walk into it.

## License

Proprietary. Free to **install and use** to instrument your own applications for
Evigauge — but you may **not** redistribute, resell, sublicense, or fork it. See
[`LICENSE`](LICENSE). This is not open-source software.

## Layout

The repo is **source + generator + generated output**. You edit `src/`; a stdlib-Python
generator (`build/build.py`) emits one distribution per harness into `dist/`. CI fails if a
committed `dist/` differs from a fresh build (`python build/build.py --check`), so the
generator is the only writer of `dist/`.

```
evigauge-cli-plugin/
  src/                         # CANONICAL source — edit here
    plugin.meta.json           # name/version/author (shared by all manifests)
    skills/evigauge-{instrument,secure,investigate,cowork,log,compress}/
      SKILL.md                 # Claude-flavored source; neutralized per harness at build
      templates/ | routes.md   # bundled assets (instrument)
    mcp/servers.json           # pxcore MCP server spec
    bin/pxcore-mcp             # self-locating shim (Codex)
    hooks/                     # dev-log Stop hook
      devlog_core.py           # harness-neutral logic
      claude.sh | codex.py | antigravity.py   # per-harness wrappers
      spec.json
  build/
    build.py                   # discovers targets, emits dist/, --check drift gate
    neutralize.py              # per-harness token rewriting + frontmatter filtering
    targets/{claude,codex,antigravity}.py      # per-harness emitters
  dist/                        # GENERATED — never hand-edit; committed for install
    claude/        (.claude-plugin/plugin.json, skills/, .mcp.json, hooks/)
    codex/         (.codex-plugin/plugin.json, .agents/skills/, .mcp.json, hooks/, install.sh)
    antigravity/   (plugin.json, .agents/skills/, mcp_config.json, hooks.json)
  .claude-plugin/marketplace.json   # Claude Code marketplace entry → ./dist/claude
  vendor/                      # bundled pxcore (pinned to vendor/SDK_VERSION)
  tests/                       # generator, neutralization, hook, and per-target build tests
  README.md | INSTALL-codex.md | INSTALL-antigravity.md
```

### Building & contributing

```bash
python build/build.py build     # regenerate dist/ from src/
python build/build.py --check   # fail if committed dist/ is stale (the CI gate)
python -m pytest tests/ -q       # generator + neutralization + hook + build tests
```

Edit skills, hooks, and MCP spec under `src/` only, then rebuild and commit `dist/`.
To bump the bundled pxcore: update `vendor/SDK_VERSION`, re-vendor `pxcore`/`pxcore_mcp`
from that `evigauge-trace` release, and rebuild.
