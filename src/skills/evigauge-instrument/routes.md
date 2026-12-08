# Evigauge integration routes — full reference

Three routes. All land at the same ingest host; they differ in how spans are
produced and shipped. Read RULE 0/1 in `SKILL.md` first — the wire contract is
identical across all three.

## Endpoints & the envelope backfill

- **Ingest host:** `EVIGAUGE_INGEST_URL` (e.g. `https://ingest.evigauge.ai`).
- **Path:** `/v1/traces` (a registered alias of `/v1/otlp/traces` — both work).
- **Auth:** header `x-evigauge-api-key: <EVIGAUGE_API_KEY>` (`evg_live_…` / `evg_test_…`).
- The ingest **backfills the tenancy envelope from the API key** when omitted:
  a stock OTel exporter with the three OTEL env vars and ZERO `evigauge.*`
  attributes still ingests — you get spans, latency, errors, and fleet topology.
  Add the `evigauge.*` attributes (RULE 1) to light up the intelligence engines.
- `evigauge.project_id` is the **project slug** from the dashboard's Projects page.
  It resolves as: span attribute `evigauge.project_id` → header
  `x-evigauge-project-id` → Resource `service.name`. A slug that matches no project
  lands in the workspace's **default** project (the dashboard shows a banner);
  a deleted project's slug is rejected (`project_deleted` in `partialSuccess`).

## One application per project (name your app)

A project holds the history of **one** application. The first app to send
telemetry **claims** the project; a *different* app sending to the same project
is **blocked** — its spans dead-letter with `project_app_conflict` in
`partialSuccess`, and the dashboard prompts the team to export the data or
export-and-clear the project to free it for the new app.

"Which app" is the **application fingerprint**, resolved per route:
- **SDK (Route 2):** `init(app="my-app")` (or `EVIGAUGE_APP`) → sets OTel
  `service.namespace`. **Set it** so the project locks to the right app.
- **Native OTLP / direct HTTP (Routes 0/1):** set the Resource/attr
  `service.namespace` to your app's name. (A real `service.name` also works, but
  the SDK's `service.name` is project-derived, so prefer `service.namespace`.)
- **AI Gateway (Route 3):** header `x-evigauge-app: my-app`.

All of an app's agents share one name (fleet nodes key on `agent.name`, not the
app name), so a multi-agent pipeline is still one app. Omit the name and the
project simply isn't app-locked. Use a **distinct** name per application.

## Route 0 — native OTLP/JSON (your existing / a fresh OTel SDK)

Best when the app already traces, and the ONLY option for JS/TS today.

**Must be OTLP/JSON, not protobuf.** Protobuf export → `415`. Set:
```
OTEL_EXPORTER_OTLP_ENDPOINT=$EVIGAUGE_INGEST_URL
OTEL_EXPORTER_OTLP_TRACES_PROTOCOL=http/json
OTEL_EXPORTER_OTLP_HEADERS=x-evigauge-api-key=$EVIGAUGE_API_KEY
```
The exporter appends `/v1/traces`. Add `evigauge.*` attributes on the spans you
already create (Python: `span.set_attribute(...)`; TS: the `evigauge_attributes.ts`
kit). Resource attributes inherit to every span, but only the envelope keys
(`service.name`, `gen_ai.*`, `agent.name`, and the five `evigauge.*` envelope
fields); any other `evigauge.*` Resource attribute is dropped, not inherited — so
set per-span attributes on the span, not the Resource.

- **Python native OTLP:** `templates/node_otlp_setup.ts` has the TS shape; for
  Python use the standard `TracerProvider` + `OTLPSpanExporter` (http/json) and
  set the three env vars above. Prefer the SDK (Route 2) for greenfield Python.
- **Next.js:** `templates/nextjs_instrumentation.ts` — `@vercel/otel` `register()`
  in `instrumentation.ts`, **server side only**.
- **Generic Node/TS:** `templates/node_otlp_setup.ts`.

## Route 1 — direct HTTP (any language, no OTel dependency)

POST a bare JSON **array** of flat span objects to `/v1/traces`. No OTel, no
collector. The right choice inside a Supabase Edge Function, a Cloudflare Worker,
or any bundle where a tracing SDK is unwelcome. This is the route verified
end-to-end in the Evigauge docs.

- **Python:** `templates/python_direct_http.py` (needs only `httpx`).
- Each span is a flat dict: `trace_id`, `span_id`, `parent_span_id`,
  `start_time_unix_ns`/`end_time_unix_ns` (ints), plus the flat dotted attributes
  of RULE 1. Compound fields are JSON strings; text fields are plain strings.

## Route 2 — the `evigauge-trace` Python SDK (greenfield Python)

Best ergonomics: auto-instrument, `@observe`, durable WAL.
```
pip install --upgrade --pre "evigauge-trace>=0.1.0a12"
```
`--pre` is required (every release is an alpha). `<0.1.0a12` dead-letters every
auto-instrumented span — do not pin below it.

```python
from evigauge.trace import init
init(
    org_id=..., workspace_id=..., project_id=...,
    backend_url=EVIGAUGE_INGEST_URL,     # the ingest host
    api_key=EVIGAUGE_API_KEY,
    transport="direct",                # POST straight to ingest; no collector/gRPC
    auto_instrument=True,
)
```
- `transport="direct"` (or env `EVIGAUGE_TRANSPORT=direct`) ships spans straight to
  `backend_url`. The default `transport="collector"` sends OTLP/gRPC to
  `collector_endpoint` (`http://localhost:4317`) and needs a collector configured
  with `encoding: json` on its `otlphttp` exporter — only pick it if the user
  already runs a collector.
- `fail_open=True` degrades gracefully if init/exporter/WAL fails (won't crash
  app startup). `sampler_rate` controls sampling.
- **capture_text:** auto-instrument captures `query_text`/`outcome_text` ONLY when
  the workspace has `capture_text: true` (fetched at init, fail-closed). See
  SKILL RULE 3. `template/python_sdk_init.py` is the adaptable starting point.

`gen_ai.*` attribute names (standard OpenTelemetry GenAI semconv), for cost +
tokens on native/direct routes:
- `gen_ai.system` (e.g. `openai`, `anthropic`)
- `gen_ai.request.model`
- `gen_ai.operation.name` (e.g. `chat`)
- `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`
- `gen_ai.usage.cache_read_input_tokens` / `cached_tokens` (cache split)
- `gen_ai.response.finish_reason`
If you omit `evigauge.cost.usd`, the backend infers cost from model + tokens.

## Route 3 — AI Gateway (OpenAI-compatible proxy, zero SDK)

When the app already calls an LLM through an **OpenAI-compatible** client, the
cheapest integration is to change **one line — the base URL** — and route calls
through the Evigauge Gateway. It forwards byte-for-byte to the provider and
captures the call (prompt, response, tokens, latency, cost) in the background. No
tracing SDK, no OTel, no code beyond the client config. Works with the OpenAI and
Anthropic SDKs, OpenRouter, and anything built on them (LangChain, LangFuse,
LiteLLM, Vercel AI SDK / Next.js, plain `requests`/`httpx`).

- **Base URL:** `https://gateway.evigauge.ai/v1`
- **Endpoints:** `/chat/completions`, `/responses`, `/completions`, `/embeddings`.
- **Auth (tenancy):** your **Evigauge key** as `Authorization: Bearer evg_live_…`
  — i.e. set the OpenAI client's `api_key` to the evg key.
- **Provider key (BYOK):** either connect the provider once in the dashboard, or
  send it per request as the header `x-provider-key: <your-openai/anthropic-key>`.
  No provider key → `412` (the one fail-closed case).
- **Headers:**
  - `x-evigauge-project-id: <project-slug>` — which project the call belongs to.
  - `x-evigauge-app: <app-name>` — the one-app-per-project fingerprint (above).
  - `x-evigauge-trace-id: <32-hex>` — optional, to stitch gateway calls into a trace.

```python
# templates/gateway_openai_client.py — the whole integration
from openai import OpenAI
client = OpenAI(
    base_url="https://gateway.evigauge.ai/v1",
    api_key="evg_live_...",                      # your EVIGAUGE key (tenancy)
    default_headers={
        "x-evigauge-project-id": "checkout-bot",
        "x-evigauge-app": "checkout-bot",        # one app per project
        "x-provider-key": "sk-...",              # your OpenAI key (or connect in dashboard)
    },
)
client.chat.completions.create(model="gpt-4o", messages=[...])   # traced, unchanged
```

```typescript
// templates/gateway_openai_client.ts — JS/TS, the whole integration (server-side only)
import OpenAI from "openai";
const client = new OpenAI({
  baseURL: "https://gateway.evigauge.ai/v1",
  apiKey: process.env.EVIGAUGE_API_KEY,          // your EVIGAUGE key (tenancy)
  defaultHeaders: {
    "x-evigauge-project-id": "checkout-bot",
    "x-evigauge-app": "checkout-bot",            // one app per project
    "x-provider-key": process.env.OPENAI_API_KEY!, // your OpenAI key (or connect in dashboard)
  },
});
await client.chat.completions.create({ model: "gpt-4o", messages: [] }); // traced, unchanged
// Vercel AI SDK: pass the same baseURL + headers to createOpenAI({...}).
```

- **Python:** `templates/gateway_openai_client.py`. **JS/TS:** `templates/gateway_openai_client.ts`.

Streaming is teed (no added latency). The Gateway path captures the LLM call
automatically; it does not need the `evigauge.*` enrichment attributes (those are
for the SDK/OTLP/direct routes). Pick this route when the user wants tracing
**without touching their code** beyond the client's base URL — or explicitly asks
for the Gateway / to "reduce the SDK dependency".

### Gateway vs SDK — what each one sees

> **Gateway = drop-in LLM cost & call observability (one span per call, no code).**
> **SDK = full agentic observability (the entire execution graph — tools, MCP,
> A2A, SQL, guardrails, reasoning).**
> Use the Gateway when you can't touch the code or only need spend/quality per
> call; use the SDK when you need to see *how* the agent actually behaved. They
> share the same backend, so you can start with the Gateway and add the SDK later
> without losing data.

The Gateway is an **out-of-process proxy** — it only sees the HTTP request/response
of each LLM call that routes through it, and writes **one standalone span per call**
(no parent/child). So:

- **It CAN capture:** prompt + completion text, model, provider, token usage
  (input/output/cache-read), cost, latency, success/error, and project/app
  attribution — across OpenAI/Anthropic/Gemini (incl. BYOK). Per-call quality
  scoring applies.
- **It CANNOT capture** (these happen *inside your app*, never crossing the proxy):
  multi-step/agentic call **structure** (no decision graph or decomposition),
  **agent-to-agent (A2A)** handoffs, **tool / function-call execution**, **MCP**
  calls, **SQL / database** calls, **guardrails**, retrieval/RAG steps, reasoning
  steps, and non-LLM compute.

For any of the "cannot" list, use the **SDK (Route 2)** or OTLP/direct
(Routes 0/1) — the SDK auto-instruments and emits the typed spans (`agent`,
`guardrail`, `retrieval`, `decomposer`, tool spans, …) that reconstruct the graph.

## Refused paths (secrets)

- **Browser React:** never emit directly from the browser — the API key would ship
  in the client bundle. Emit from a server route handler / API route / proxy that
  holds the key, and forward the browser's query/answer to it.
- **React Native / Expo:** same — instrument the app's backend or a thin server
  proxy, not the device app.
