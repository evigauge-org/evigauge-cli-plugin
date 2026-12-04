#!/usr/bin/env python3
"""Antigravity Stop hook: nudge dev-log enrichment on a normal task finish.

Antigravity's Stop fires with a terminationReason; a normal finish is NO_TOOL_CALL. We only
nudge then, and only when not already continuing (continuationActive) so it can't loop.
Emits {"decision":"continue","reason":...} to carry the enrichment instruction. Fail-open.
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
    if data.get("terminationReason") != "NO_TOOL_CALL" or data.get("continuationActive"):
        print("{}")
        return
    try:
        nudge = pending_nudge(data.get("cwd") or ".")
    except Exception:
        nudge = None
    print(json.dumps({"decision": "continue", "reason": nudge}) if nudge else "{}")


if __name__ == "__main__":
    main()
