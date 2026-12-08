/**
 * Evigauge AI Gateway — trace LLM calls by changing ONE line (Route 3), JS/TS.
 *
 * No tracing SDK, no OpenTelemetry, no `evigauge.*` attributes. Point your
 * existing OpenAI-compatible client at the Evigauge Gateway; it forwards
 * byte-for-byte to the provider and captures the call (prompt, response, tokens,
 * latency, cost) in the background. This is the lightest on-ramp for a Next.js /
 * Node / TypeScript app that already calls an LLM.
 *
 * Works with the `openai` npm SDK, the Vercel AI SDK, LangChain.js, OpenRouter,
 * and anything that takes a base URL. SERVER SIDE ONLY — the Evigauge key is a
 * secret and must never reach a browser bundle (call this from a route handler,
 * server action, or API route, never a client component).
 *
 * Install:  npm i openai
 *
 * Env (placeholders in .env.example; real values in a gitignored .env.local):
 *   EVIGAUGE_GATEWAY_URL = https://gateway.evigauge.ai/v1
 *   EVIGAUGE_API_KEY     = evg_live_...     # your Evigauge key (tenancy/auth)
 *   EVIGAUGE_PROJECT_ID  = checkout-bot     # project slug
 *   EVIGAUGE_APP         = checkout-bot     # one-app-per-project fingerprint
 *   OPENAI_API_KEY       = sk-...           # BYOK provider key (or connect in dashboard)
 */
import OpenAI from "openai";

/**
 * An OpenAI client that traces every call through Evigauge.
 *
 * - `apiKey` is your EVIGAUGE key → sent as `Authorization: Bearer evg_...`
 *   (that is how the Gateway identifies your workspace), NOT the provider key.
 * - `x-provider-key` is your real provider key (BYOK). Omit it only if you have
 *   connected the provider in the Evigauge dashboard; otherwise the Gateway
 *   returns 412 (no key to forward with).
 * - `x-evigauge-app` locks this project to THIS application. A second app sending
 *   to the same project is blocked (project_app_conflict) — give each app a
 *   distinct name. All of one app's agents share the name.
 */
export function gatewayClient(): OpenAI {
  const headers: Record<string, string> = {
    "x-evigauge-project-id": process.env.EVIGAUGE_PROJECT_ID ?? "default",
    "x-evigauge-app": process.env.EVIGAUGE_APP ?? "",
    // BYOK; omit if the provider is connected in the Evigauge dashboard.
    "x-provider-key": process.env.OPENAI_API_KEY ?? "",
  };

  return new OpenAI({
    baseURL: process.env.EVIGAUGE_GATEWAY_URL ?? "https://gateway.evigauge.ai/v1",
    apiKey: process.env.EVIGAUGE_API_KEY, // the EVIGAUGE key, not the provider key
    defaultHeaders: Object.fromEntries(Object.entries(headers).filter(([, v]) => v)),
  });
}

/**
 * Minimal end-to-end check. Run from a server context (e.g. `tsx gateway_openai_client.ts`):
 *   const client = gatewayClient();
 *   const resp = await client.chat.completions.create({
 *     model: "gpt-4o",
 *     messages: [{ role: "user", content: "Say hi in five words." }],
 *   });  // ← unchanged call site, now traced in Evigauge
 *   console.log(resp.choices[0].message.content);
 *
 * VERCEL AI SDK: pass the same baseURL + headers to the provider factory, e.g.
 *   import { createOpenAI } from "@ai-sdk/openai";
 *   const openai = createOpenAI({
 *     baseURL: process.env.EVIGAUGE_GATEWAY_URL ?? "https://gateway.evigauge.ai/v1",
 *     apiKey: process.env.EVIGAUGE_API_KEY,
 *     headers: {
 *       "x-evigauge-project-id": process.env.EVIGAUGE_PROJECT_ID ?? "default",
 *       "x-evigauge-app": process.env.EVIGAUGE_APP ?? "",
 *       "x-provider-key": process.env.OPENAI_API_KEY ?? "",
 *     },
 *   });
 *   // then use `openai("gpt-4o")` with generateText / streamText as usual.
 */
