---
name: cowork
description: Run the Evigauge Cowork orchestrator for this project. On each milestone (manual, git or file-watch trigger) it audits the repo, has YOUR agent pick the tasks from a printed prompt, routes them, and dispatches the work to Claude Code, Codex or Antigravity either automatically or with your approval, then reads the append-only iteration log so each agent rectifies the items it missed on the next cycle. Use when the user wants an ongoing security-and-quality loop across coding agents, wants to set up Cowork goals and mode, run a milestone cycle, check iteration status, or start the local control daemon.
when_to_use: "Setting up or running the Cowork loop (init, a milestone run, status, daemon) so security findings are audited, routed to the right coding agent, and rectified over successive iterations, under human review by default."
user-invocable: true
argument-hint: "[optional: 'init', 'run', 'status', 'daemon', a trigger (manual|git|watch), a git ref, or a project dir]"
---

# Evigauge Cowork — milestone audit, route, dispatch, rectify

You are driving **this developer's own agent** (you) through the Cowork loop:
**init/goals → trigger milestone → audit → task selection (you) → route → dispatch
(auto or HITL) across Claude Code / Codex / Antigravity → read the iteration log, and each
agent rectifies its own missed items on the next cycle.** Every deterministic step shells
out to the local `evigauge cowork` CLI; the reasoning is yours. Default mode is
human-in-the-loop, not autopilot.

Free-form user instruction (if any): `$ARGUMENTS`

---

## RULE 0 — hard constraints, all non-negotiable

1. **Zero internal LLM.** Planning and task selection are done by **you, the developer's
   own agent**, from the prompt the CLI prints. Evigauge spends zero inference. The
   engine and the daemon are local and deterministic. Do not hand the selection prompt
   to any other model or service.
2. **Zero egress of evidence.** Never post, upload or send anywhere any finding,
   evidence, trace text, audit output or the iteration log. Everything stays on local
   paths. The daemon is **loopback-only (127.0.0.1) and token-authed**; never expose it
   beyond loopback (no tunnel, port-forward, `0.0.0.0` or proxy) and never print or
   paste its token (`.evigauge/cowork/daemon-token`, mode 0600).
3. **HITL by default.** Initialize with `--mode hitl` (the default). **Auto mode is an
   explicit opt-in that only the user can choose**; never switch to `--mode auto`
   yourself, never suggest it as the default, and say plainly that it lets agents act
   without per-task approval.
4. **HITL before writing ANY file into the developer's repo.** You may write scratch
   files (such as your planner reply) under `~/.evigauge/cowork/` or the scratchpad
   freely. You do **not** write or let a dispatched agent write any file into the repo
   (including `.evigauge/cowork/` config, goals, a CI file, or code fixes) until you have
   shown the exact content or change and the user said yes. Wait for the yes.

### Trust-boundary disclosure (state this to the user before running anything)

> - The CLI data plane makes **no LLM call** and no egress except authenticated pulls from the dev's **own** Evigauge tenant.
> - Findings, evidence, and the report are written to **local** paths only.
> - Only **verdict + finding categories** go to a shared CI comment (same boundary `evigauge shipcheck` already enforces).
> - Inherent & disclosed: because analysis is driven through the dev's own agent, **trace text reaches whatever model provider backs that agent**. This is opt-in by the dev choosing to run it; the skill states it plainly.

Say this plainly, including the last bullet, and get the user's go-ahead. If they are
not comfortable with trace text reaching their agent's model provider, stop here.

---

## RULE 1 — the real CLI surface (do not invent anything else)

The CLI is part of `evigauge-trace`; install if missing:
`pip install --upgrade --pre evigauge-trace`. If `evigauge cowork --help` does not list
what you need, say so and stop rather than hand-rolling it.

The only subcommands are `init`, `run`, `status`, `daemon`. All take
`--project DIR` (default: the current directory).

```bash
evigauge cowork init   --project DIR --mode {auto|hitl}                    # default hitl
evigauge cowork run    --project DIR --trigger {manual|git|watch} [--ref <ref>] [--planner-reply-file <file>]
evigauge cowork status --project DIR                                       # iteration count
evigauge cowork daemon --project DIR --port 8765                           # loopback-only, token-authed control API
```

Honest limits:
- A clean cycle is **not** proof the project is secure. Never call it "secure".
- Antigravity headless dispatch may be unavailable; if so that agent is HITL-only and
  you hand its items to the user instead of dispatching.
- Cite exact finding or event ids from the audit output when you select or explain a
  task. No id, no task.

---

## Workflow (follow in order)

1. **Disclose and confirm** (RULE 0 trust boundary). Wait for a yes.
2. **Init / goals.** If the project has no Cowork config, show the user what
   `evigauge cowork init` will create (the per-project config under `.evigauge/cowork/`)
   and the goals it will encode, ask which mode they want (recommend `hitl`), and wait
   for a yes before writing (RULE 0.4):
   ```bash
   evigauge cowork init --project . --mode hitl
   ```
   Run it with `--mode auto` only if the user explicitly asked for auto.
3. **Trigger a milestone.** Take the trigger from `$ARGUMENTS` if given (`manual`,
   `git` with an optional `--ref`, or `watch`), otherwise ask:
   ```bash
   evigauge cowork run --project . --trigger manual
   evigauge cowork run --project . --trigger git --ref <ref>
   ```
   The CLI audits the project. In HITL it **prints a task-selection prompt** and
   returns status `awaiting_planner`.
   `run` appends to the iteration log, and handoff tasksets are written, under the
   local `.evigauge/cowork/` directory created at the already-confirmed `init` step,
   so this is not an unannounced repo write. Recommend adding `.evigauge/` to
   `.gitignore`. HITL-before-write still applies to config, goals, CI, and code.
4. **Task selection — you do this.** Read the printed prompt and answer it yourself,
   citing exact finding ids. Save your reply to a local scratch file (not in the repo),
   show it to the user, and re-run with it:
   ```bash
   evigauge cowork run --project . --trigger manual --planner-reply-file <file>
   ```
   Keep the same `--trigger`/`--ref` as step 3. Do not send the prompt anywhere else.
5. **Route and dispatch.** The CLI routes each selected task to the agent best suited to
   it. Report the routing to the user.
   - **HITL (default):** show each proposed dispatch and the files it would touch; wait
     for a yes per RULE 0.4 before any agent writes into the repo.
   - **Auto (only if the user opted in):** dispatch proceeds without per-task approval;
     still report what was dispatched to which agent.
6. **Read the iteration log and rectify.** Check progress with
   `evigauge cowork status --project .` and read the append-only iteration log the cycle
   wrote locally. Each agent is fed the slice of the log it missed, so on the **next**
   cycle (return to step 3) it rectifies its own missed items. Summarize for the user:
   what was fixed, what each agent still missed, and what the next cycle will pick up.
7. **Daemon (optional).** If the user wants the desktop app or an external trigger,
   start the local control API and explain it is loopback-only and token-authed:
   ```bash
   evigauge cowork daemon --project . --port 8765
   ```
   Do not expose the port, and do not reveal the token.

`$ARGUMENTS` of `status` runs only `evigauge cowork status`; `daemon` runs only step 7;
`init` runs only step 2. None of them need the planner step.

## Definition of done
- The trust boundary was disclosed and acknowledged before any run.
- Selection was done by you (the developer's own agent) from the printed prompt, citing ids.
- Mode is `hitl` unless the user explicitly opted into `auto`.
- Nothing was written into the repo, and no agent was dispatched to write, without an
  explicit yes (HITL); nothing was posted anywhere.
- The iteration log was read and the next cycle's rectification items were reported.
- You stated the honest limit: a clean cycle does not prove the project is secure.
