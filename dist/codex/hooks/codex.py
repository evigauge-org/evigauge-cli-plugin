#!/usr/bin/env python3
"""Codex Stop hook: nudge dev-log enrichment via {"decision":"block","reason":...}.

Codex re-prompts the turn with `reason`. Must print valid JSON on exit 0. Gates on
stop_hook_active so it can never loop. Fail-open: any problem prints {} (allow stop).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from devlog_core import pending_nudge  # noqa: E402


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if data.get("stop_hook_active"):
        print("{}")
        return
    try:
        nudge = pending_nudge(data.get("cwd") or ".")
    except Exception:
        nudge = None
    print(json.dumps({"decision": "block", "reason": nudge}) if nudge else "{}")


if __name__ == "__main__":
    main()
