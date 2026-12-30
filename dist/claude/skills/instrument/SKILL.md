---
name: instrument
description: Instrument this project for Evigauge observability. Use when the user wants to add Evigauge tracing, wire up evigauge-trace, send spans to Evigauge, set up OTLP export to Evigauge, or debug why Evigauge spans/panels are empty. Detects the tech stack (Python, Next.js, Node, React, React Native), chooses the correct integration route, writes the code and env, and verifies a span lands with zero dead-letters.
when_to_use: "Adding or fixing Evigauge instrumentation in any codebase; debugging dead-lettered spans or empty Evigauge dashboard panels."
user-invocable: true
argument-hint: "[optional instruction, e.g. 'use direct http' or 'attribute per end user']"
---

# Evigauge Instrument

You are wiring a project into Evigauge observability. Your job is not to paste a
template — it is to instrument **this** project correctly, explain your route
choice, and prove a span lands. Every failure mode here is **silent** (HTTP 202,
then the span is dropped), so "instrumented" without "a span verified in the
dashboard" is NOT done.

Free-form user instruction (if any): `$ARGUMENTS`

Bundled files you will read and adapt (paths relative to this skill dir; use
`${CLAUDE_SKILL_DIR}` when running them):
- `routes.md` — the full per-route reference. **Read it before instrumenting.**
- `templates/` — correct-by-construction starting points, one per route.

---

## RULE 0 — the wire format. Read this first; it is the #1 cause of broken setups.

OpenTelemetry span attributes hold **only** primitives: `bool`, `str`, `int`,
`float`, or arrays of those. **An attribute value is NEVER a nested object/dict
("JSON blob").** Evigauge's ingest enforces this end-to-end. Break it and the
**entire span dead-letters silently**.

Two consequences you must encode in every line of instrumentation you write:

### 0a. Compound fields are JSON **strings**, never objects
The fields `evigauge.sources`, `evigauge.decision`, `evigauge.reliability_inputs`,
`evigauge.plan` are each sent as **one `json.dumps(...)` / `JSON.stringify(...)`
string**:

```python
# ✅ CORRECT
span.set_attribute("evigauge.sources", json.dumps({
    "consulted": [...], "used": [...], "dropped": [...], "scores": {...}}))
```
```python
# ❌ WRONG — passing a dict/object as the attribute value. Two silent failures,
#    both verified against the ingest:
#      • OTel SDK route: set_attribute rejects non-primitives → the attribute is
#        DROPPED (stored as None). Span survives but evigauge.sources is gone →
#        the sources/reliability engines get nothing.
#      • OTLP-envelope / direct-HTTP route: the object arrives as a kvlist / raw
#        dict whose shape ≠ the JSON string the validator expects → the WHOLE
#        span is DEAD-LETTERED ("Extra inputs are not permitted").
#    Either way you lose data silently. Always JSON.stringify / json.dumps.
span.set_attribute("evigauge.sources", {"consulted": [...], "used": [...]})
```
Inside `evigauge.sources`, `consulted`/`used`/`dropped` are **arrays of strings**
(URLs or stable ids) — never `{id, title}` objects. Even one extra/unknown key
inside the compound object dead-letters the span (`extra="forbid"` on the nested
model too).

### 0b. query_text / outcome_text are plain **strings**, NOT JSON
These are different from the compound fields — set the raw text directly:
```python
span.set_attribute("evigauge.query_text",   "the user's actual question")   # ✅
span.set_attribute("evigauge.outcome_text", "the final answer text")        # ✅
```
Never `json.dumps` them. They feed the content-reliability, decomposition,
sources-grounding, and savings engines. See RULE 3.

### 0c. cost is flat dotted scalars, not a blob
`evigauge.cost.usd` (float) and `evigauge.cost.model_pricing_version` (string) are two
**separate scalar** attributes. Do not send a nested `cost` object.

### 0d. the envelope is flat on both transports
- Native OTLP/JSON: `resourceSpans → scopeSpans → spans`, attributes a typed list
  `[{ "key": ..., "value": { "stringValue": ... } }]`.
- Direct HTTP: a bare JSON **array** of flat span objects.
Neither is a nested JSON blob of the span.

---

## RULE 1 — only these `evigauge.*` attribute keys exist

Any other `evigauge.*` key is not stored: the span arrives without it, and the ingest
response names it in `ignoredFields`. A key below with a wrong type or value still
dead-letters the span. Allowed keys:

| Key | Type on wire | Notes |
|---|---|---|
| `evigauge.schema_version` | string | **required**, always `"1.0"` |
| `evigauge.org_id` | string | **required** |
| `evigauge.workspace_id` | string | **required** — the workspace UUID |
| `evigauge.project_id` | string | **required** — the project slug from the Projects page (unknown → default project) |
| `evigauge.trace_id` | string | **required** — 32-hex; keep identical to the OTel trace id |
| `evigauge.user_id` | string | optional generic tag |
| `evigauge.end_user` | string | optional actor id/email → per-user alignment |
| `evigauge.reasoning_role` | string enum | `decomposer research analysis critique synthesis arbiter retrieval guardrail post_process` |
| `evigauge.node_type` | string enum | `decomposer classifier agent guardrail post_process retrieval` |
| `evigauge.parent_reasoning_id` | string | optional DAG link |
| `evigauge.query_text` | string | see RULE 3 |
| `evigauge.outcome_text` | string | see RULE 3 |
| `evigauge.request_hash` | string | optional — fingerprint of the request, so repeats are found without the text; the Python SDK sets it |
| `evigauge.sources` | JSON string | keys: `consulted, used, dropped` (string[]), `scores` ({id:0..1}) |
| `evigauge.source_meta` | JSON string | optional, opt-in: `{id: {name?, citation?, kind?}}` keyed by the SAME ids as `evigauge.sources` — real document name + citation for the source ledger (helper: `setEvigaugeSourceMeta`) |
| `evigauge.conversation_id` | string | optional: groups a chat's traces into one conversation thread on the dashboard (helper: `setEvigaugeConversation`); NOT the same as correlation_id (which is fleet grouping) |
| `evigauge.decision` | JSON string | keys: `rules_fired` (string[]), `scores`, `selected`, `alternatives` |
| `evigauge.reliability_inputs` | JSON string | opaque object for the server scorer |
| `evigauge.plan` | JSON string | opaque structured plan |
| `evigauge.cost.usd` | float | flat scalar |
| `evigauge.cost.model_pricing_version` | string | flat scalar |
| `evigauge.prompt_id` | string | optional — pins a prompt's identity for Ship Check (RULE 4) |
| `evigauge.prompt_label` | string | optional — human name shown instead of a hash |
| `evigauge.prompt_version` | string | optional — client-computed version hash (RULE 4) |

Note these three are **flat and un-dotted** — `evigauge.prompt_id`, NOT
`evigauge.prompt.id`. A dotted `evigauge.prompt.*` key is not in the envelope and
is not stored.

Do **not** set `evigauge.reliability` — the server computes it. `gen_ai.*` keys
(model, tokens, system) are allowed and are NOT under the `evigauge.*` `extra=forbid`
envelope; use the standard OpenTelemetry GenAI names (see `routes.md`).

---

## RULE 2 — pick the route, and say why out loud

Detect the stack, state what you found, then announce the route and the reason —
this narration is the point ("we'll use native OTLP here because …").

| Detected | Route | One-line reason |
|---|---|---|
| Python, greenfield / not on OTel | `evigauge-trace` SDK, `transport="direct"` | auto-instrument + WAL, least code |
| Python, already using OpenTelemetry | native OTLP/JSON | reuse their pipeline, no new dep |
| Next.js | native OTLP from a **server** context (`instrumentation.ts`) | `@vercel/otel` is standard; key stays server-side |
| Generic Node/TS server | native OTLP/JSON | no Evigauge npm package exists yet |
| Browser React (client) | **REFUSE the client path** → emit from a server route/proxy | an API key must never ship to a browser bundle |
| React Native / Expo | **REFUSE the client path** → emit from the app's backend/proxy | same secret-in-bundle hazard |
| Any language with an HTTP client | direct HTTP (Route 1) | works from edge functions, workers, anywhere |
| App already calls an **OpenAI-compatible** API and wants tracing **without touching code** | **AI Gateway (Route 3)** — point the client's base URL at `https://gateway.evigauge.ai/v1` | zero SDK; one-line config; works with LangChain / LiteLLM / OpenRouter / Next.js / OpenAI & Anthropic SDKs |

There is **no `@evigauge/trace` npm package.** JS/TS uses native OpenTelemetry JS
exporting OTLP/JSON to Evigauge, plus the `evigauge_attributes.ts` helper kit for the
`evigauge.*` attributes. Do not tell the user to `npm install @evigauge/trace`.

**The Gateway (Route 3)** is the lightest path when the app already uses an
OpenAI-compatible client: change the base URL to `https://gateway.evigauge.ai/v1`,
set `api_key` to the **Evigauge** key (`evg_live_…`), and forward the provider key
BYOK via `x-provider-key` (or connect it in the dashboard). It captures the call
in the background — no SDK, no `evigauge.*` attributes. See `routes.md` Route 3 and
the ready templates: `templates/gateway_openai_client.py` (Python) and
`templates/gateway_openai_client.ts` (JS/TS — `openai` npm SDK, with a Vercel AI SDK
snippet). Prefer it when the user says "reduce the SDK dependency" or "just trace my
existing OpenAI/LangChain/LiteLLM calls" — and it's the simplest on-ramp for a
JS/TS/Next.js app, since there is no `@evigauge/trace` npm package.

**Scope — set expectations.** The Gateway is a proxy: it sees only the LLM
request/response and writes **one span per call**. It gives you cost, tokens,
latency, prompt/response and per-call quality — but it **cannot** see tool/MCP
execution, agent-to-agent handoffs, SQL/DB calls, guardrails, or reasoning
structure (those run inside the app and never cross the proxy). If the user needs
that agentic detail — the decision graph, reliability/decomposition panels — route
them to the **SDK (Route 2)** or OTLP/direct, not the Gateway. One line:
*Gateway = drop-in LLM cost & call observability; SDK = full agentic observability.
Same backend, so Gateway now and add the SDK later loses nothing.*

### Name the application — one app per project

A project holds **one** application's history. The first app to send telemetry
claims it; a **second app on the same project is blocked** (`project_app_conflict`
in `partialSuccess`), and the dashboard prompts export / export-and-clear to free
it. So whichever route you pick, **name the app**:
- SDK (Route 2): `init(app="my-app")` or `EVIGAUGE_APP` → OTel `service.namespace`.
- Native OTLP / direct HTTP (Routes 0/1): set Resource `service.namespace`.
- Gateway (Route 3): header `x-evigauge-app: my-app`.

Give each application a **distinct** name; all of one app's agents share it (fleet
nodes key on `agent.name`, not the app name), so a multi-agent pipeline is one app.
Omit it and the project just isn't app-locked.

---

## RULE 3 — query_text / outcome_text placement (or the engines run blind)

The engines scan the whole trace and take the **first non-empty `query_text`** and
the **last non-empty `outcome_text`**. So:
- Put `evigauge.query_text` on the **earliest** span (the real user question).
- Put `evigauge.outcome_text` on the **latest** span (the final answer).
- Don't scatter partial text onto middle spans — first/last-non-empty can pick wrong.

Two silent-emptiness traps:
1. **`capture_text` opt-in — SDK auto-instrument path only.** The `evigauge-trace`
   SDK will NOT capture text unless the workspace has `capture_text: true` (it
   fetches this at `init()`, fail-closed to off). If the user is on the SDK route
   and wants reliability/decomposition panels, tell them to enable capture_text
   for the workspace, OR set `evigauge.query_text`/`evigauge.outcome_text` explicitly.
   Direct-HTTP and native-OTLP routes set the attributes themselves — no gate.
2. **64 KB cap.** Text is truncated at 65536 bytes; very long prompts/answers keep
   only the first 64 KB. (Raised from 16 KB in `0.1.0a34`; tunable on the SDK with
   the `EVIGAUGE_TEXT_CAP_BYTES` env var. On the direct-HTTP / native-OTLP routes you
   cap it yourself — match this value so what you send equals what is stored.)

(Query/outcome/decision/sources are PII-redacted at ingest — expected.)

---

## RULE 4 — on an LLM span, `query_text` is the PROMPT, and it needs role boundaries

On a span that represents an **LLM call** (it carries `gen_ai.request.model` and
token counts), Evigauge reads `evigauge.query_text` as **the rendered prompt** — that
is what Ship Check versions and evaluates, and what the Savings Advisor measures a
cacheable prefix from.

**The trap (it is silent, and it destroys the prompt registry):** if you render the
prompt by concatenating the messages' content with a space —

```python
# ❌ WRONG — no boundary between the authored prompt and the per-call content
qt = " ".join(m["content"] for m in messages)
```

— then nothing separates the developer's authored system prompt from the user's
question. Evigauge derives a prompt's identity by masking out the per-call parts, and
with no boundary it cannot find them: **every call hashes as its own "prompt"**, and
the Prompts page fills with thousands of one-call rows instead of one prompt with a
version history. Render the messages with **role headers**:

```python
# ✅ CORRECT — the boundary is visible, so the per-call content can be masked out
qt = "\n\n".join(f"{m['role']}:\n{m['content']}" for m in messages)
span.set_attribute("evigauge.query_text", qt[:65536])
```
```typescript
// ✅ CORRECT (TS)
const qt = messages.map(m => `${m.role}:\n${m.content}`).join("\n\n");
span.setAttribute("evigauge.query_text", qt.slice(0, 65536));
```

The `evigauge-trace` SDK (>= 0.1.0a13) does this for you on the auto-instrument path.
On the **direct-HTTP and native-OTLP routes you are rendering the text yourself**, so
this rule is on you.

**Pinning the identity (optional, recommended for teams using the CI gate).** Set
`evigauge.prompt_id` to a stable name of your own (`"triage"`, `"summarizer"`) and
Evigauge uses it instead of the derived hash — grouping becomes exact, and
`evigauge shipcheck` can match a changed prompt to its baseline without guessing.
`evigauge.prompt_label` gives it a display name.

**Privacy path:** a workspace that will not send prompt text can compute the version
hash client-side, send `evigauge.prompt_id` + `evigauge.prompt_version` and **no
`query_text` at all**. They keep prompt versioning and every cost/latency diff; they
lose only the text-based prompt-quality checks.

**Also cheap and worth setting on an LLM span:** `gen_ai.request.temperature` and
`gen_ai.request.max_tokens` (standard OTel GenAI keys, not under the `evigauge.*`
envelope). They are part of the shipped config, so a temperature change with an
unchanged prompt is still caught as a change.

---

## RULE 5 — if the project is agentic, surface `evigauge audit`

While detecting the stack you will often see the markers of an agentic app: an
`.mcp.json` (or `.cursor/mcp.json`, `claude_desktop_config.json`), a `.claude/agents/`
directory, hooks in `.claude/settings.json`, or in-code tool definitions. When you
do, **tell the user about `evigauge audit`** — it ships in the same `evigauge-trace`
package and runs automatically as Gate 3 of `evigauge shipcheck`:

```bash
evigauge audit --map agentmap.html
```

It maps their agents / MCP servers / tools / hooks and security-audits the topology
against the NSA MCP guidance (poisoned tool descriptions incl. hidden-unicode,
cleartext credentials, unpinned `npx -y`/`uvx` boot-time code execution,
shell-spawning servers, tool-name collisions, and secret→internet exfiltration
paths), with a committed `.evigauge/agentmap.lock` that turns a silent capability
change into a reviewable PR diff.

It is **100% local and zero-egress** — no network, no LLM, nothing it finds leaves
the machine — so it is safe to run on any repo, including one that has never sent a
trace. This is a *mention*, not part of your instrumentation task: point them at it,
don't run it unless asked. Do **not** conflate it with instrumentation — audit needs
no API key and no spans.

---

## RULE 6 — human-in-the-loop checkpoints: confirm before you install, edit, or egress

Instrumentation touches the user's dependencies, their source files, and — at the
verify step — the **network** (it sends a span, authenticated with their API key, to
the ingest endpoint). None of those happen silently. Stop at each checkpoint below,
show exactly what you are about to do, and **wait for a yes**. Detecting the stack and
reading files is free and needs no gate; the gates are on the actions that change
something or leave the machine.

| 🛑 Checkpoint | Before you… | Show, then wait for yes |
|---|---|---|
| **1. Plan** | write or install anything | the route you chose + why (RULE 2), the exact files you will create/modify, and the dependency + version you will install. One consolidated approval. |
| **2. Install** | run `pip install` / `npm install` | the exact command and pinned version (RULE 6 pins are load-bearing). Skip re-asking if it was covered in the Plan and unchanged. |
| **3. Edit code** | modify the user's real entrypoints | the concrete diff/edit per file. Adapting a template into *their* code is a real change — never apply it unseen. |
| **4. Egress (verify)** | run the verify probe | that it will **send one span over the network** to `EVIGAUGE_INGEST_URL` using their API key. This is the only step that leaves the machine — name it as such and get explicit consent before the call. |

Writing **placeholders** into `.env.example` is low-risk (no secret, no egress) — fold
it into the Plan; don't add a separate gate for it. If the user says "just do it" / "no
need to confirm each step", honor that: collapse to the single Plan gate + the Egress
gate (egress always gets its own confirmation — a network call with their key is not
something to assume). If they pass `$ARGUMENTS` that already decides the route (e.g.
"use direct http"), the Plan gate still applies, but you have less to ask.

---

## Workflow (follow in order)

1. **Detect** the stack from `pyproject.toml` / `requirements.txt` / `*.py` and
   `package.json` (inspect deps: `next`, `react-native`/`expo`, `react`, else
   Node). State findings. *(No gate — reading only.)*
2. **Read `routes.md`** and pick the route (RULE 2). Announce it and the reason.
3. **🛑 Checkpoint 1 — Plan.** Present the route + reason, the files you will
   create/modify, and the dependency + version. **Wait for approval** (RULE 6).
4. **Install** the dependency the idiomatic way — **🛑 Checkpoint 2** if not already
   approved in the Plan. Pins that are load-bearing:
   - Python SDK: `pip install --upgrade --pre "evigauge-trace>=0.1.0a13"`
     (the `--pre` is REQUIRED — every release is an alpha; `<0.1.0a12`
     dead-letters every auto-instrumented span, and `<0.1.0a13` space-joins the
     captured prompt so the prompt registry splits per call — RULE 4). Add
     `[litellm]` if litellm present. The current release is **`0.1.0a34`**, which
     raises the captured-text cap to 64 KB (tunable via `EVIGAUGE_TEXT_CAP_BYTES`);
     `init(app="...")` one-app-per-project landed in a33 — see "Name the application".
   - Native OTLP (Python): `opentelemetry-sdk opentelemetry-exporter-otlp-proto-http`.
   - Next.js / Node: `@vercel/otel @opentelemetry/api` (or `@opentelemetry/sdk-*`).
5. **Instrument** by adapting the matching template to the user's real
   entrypoints and their `$ARGUMENTS` instruction — **🛑 Checkpoint 3: show the diff
   per file and wait for yes** before applying. Copy `evigauge_attributes.ts` (or the
   Python equivalent in the template) into their project if they want the `evigauge.*`
   intelligence attributes. Obey RULE 0 / RULE 1 in every attribute.
6. **Write env** — append the canonical placeholders from
   `templates/env.example.block` to the project's `.env.example` (create it if
   absent). **Placeholders only — never real secrets, never into a committed
   `.env`.** Use the SAME var names the generated init code reads (they come from
   the same template, so they cannot drift). *(No separate gate — covered by the Plan.)*
7. **Verify a span lands — 🛑 Checkpoint 4 (egress).** This step **sends a span over
   the network** to `EVIGAUGE_INGEST_URL` with the user's API key — confirm before you
   run it. Then run the matching probe (`templates/verify_span.py` or `verify_span.ts`):
   it emits one span and polls the read path. Confirm: HTTP 2xx, `partialSuccess`
   empty / zero dead-letters, and — if text was configured — `query_text`/`outcome_text`
   arrived NON-EMPTY. If it dead-letters, diagnose against RULE 0/1/3 and fix before
   declaring done.

## Definition of done
- The chosen route is wired into the user's actual code, not a stub.
- `.env.example` carries the canonical placeholders, matching the code.
- One span has been emitted and **verified present in Evigauge with zero
  dead-letters** (and non-empty text if text was configured).
- If you instrumented **LLM call spans** and are rendering `query_text` yourself
  (direct-HTTP / native-OTLP routes), the prompt is rendered with **role headers**
  (RULE 4) — not a space-join. Otherwise the prompt registry splits per call.
- You told the user which route you used, why, and what env values they must fill in.

Report honestly: if the verify step could not run (no network, missing key),
say so and give the exact command for the user to run — do not claim success.

## Next step — onboard the estate (`evigauge onboard`)
Once at least one span is verified landing (above), tell the developer they can
analyze their whole AI estate with one command — no extra config:

```bash
evigauge login      # device-flow auth (once) — or connect a cloud account
evigauge onboard    # samples recent traces → builds the ontology → one cumulative inference
```

`evigauge onboard` returns a single read of what to optimize (prompt, routing,
fleet, operations) with estimated monthly savings, and fills the dashboard plus
the operational-ontology view. It needs the developer logged in and some traces
already flowing — which the instrumentation above provides. Surface it as the
natural next step once instrumentation is verified; don't run it for them.

**Running the CLI from a non-Python (JS/TS/Next.js) project.** The `evigauge` CLI
ships in the Python package `evigauge-trace`, but **none of its commands are
Python-project-specific** — `login`/`whoami`/`switch`/`logout` (browser device-flow
auth), `onboard`, `live`, `shipcheck`, `audit` (scans `.ts/.tsx/.js/.jsx/.mjs` +
`package.json` + MCP configs, skips `node_modules`/`.next`), and `import` all work
on a JS/TS codebase. The only requirement is Python on the machine. For a dev who
isn't in a Python project, don't tell them to `pip install` into their app — give
them an **isolated** path so nothing touches their project:

```bash
# Zero install — ephemeral, nothing added to the project or global Python:
uvx --from evigauge-trace evigauge login
uvx --from evigauge-trace evigauge audit --map agentmap.html
# (for shipcheck's YAML extra: uvx --from "evigauge-trace[shipcheck]" evigauge shipcheck)

# Or install once as an isolated global tool, then just `evigauge <cmd>`:
pipx install evigauge-trace     # (pipx install "evigauge-trace[shipcheck]" for shipcheck)
evigauge login && evigauge audit
```

The same package also ships the pxcore CLIs — `pxcore-mcp` (MCP server; `--http` is
built for **Next.js / serverless** callers) and `pxcore-proxy` (in-path compression
proxy you point any LLM client's base URL at). Both run the same isolated way, e.g.
`uvx --from evigauge-trace pxcore-mcp --http`. (For *in-app library* compression in
JS/TS, there's also the native npm port `@evigauge_ai/pxcore` — no Python needed.)

Once installed either way, **every** command below works identically regardless of
the app's language.

**The `evigauge` CLI (ships in `evigauge-trace`) — mention the relevant ones:**

| Command | What it does |
|---|---|
| `evigauge login` | Device-flow auth, once (mints a scoped key). |
| `evigauge onboard` | Sample traces → ontology → one cumulative savings read. |
| `evigauge live` | Tail spans as they land — a fast "is my instrumentation working?" check during setup. |
| `evigauge shipcheck` | The pre-merge PR gate (RULE 4); no LLM call. |
| `evigauge audit` | Local, zero-egress agent-map + MCP security audit (RULE 5). |
| `evigauge import` | Import local trace files (e.g. an OpenTelemetry/JSON dump) into Evigauge. |

These are *mentions* keyed to what the user is doing — point them at the fitting
one; don't run it unless asked.
