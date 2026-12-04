"""Shared dev-log Stop-hook logic — harness-neutral.

Decides whether to nudge the agent to enrich pending dev-log commit entries. The per-harness
wrappers (claude.sh, codex.py, antigravity.py) translate this into each tool's Stop contract.
Fail-open: any problem returns None (no nudge) so a Stop is never trapped.
"""
from __future__ import annotations

import glob
import os
from typing import Optional


def count_pending(repo_root: str = ".") -> int:
    entries = os.path.join(repo_root, ".evigauge", "devlog", "entries")
    if not os.path.isdir(entries):
        return 0
    n = 0
    for path in glob.glob(os.path.join(entries, "*.md")):
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if line.strip() == "enriched: false":
                        n += 1
                        break
        except OSError:
            continue
    return n


def pending_nudge(repo_root: str = ".") -> Optional[str]:
    """Nudge text if the repo has un-enriched dev-log entries, else None."""
    c = count_pending(repo_root)
    if c <= 0:
        return None
    return (
        f"The Evigauge dev-log has {c} commit entr(ies) awaiting reasoning "
        "(enriched: false) under .evigauge/devlog/entries/. Invoke the Evigauge dev-log "
        "skill and enrich them: for each pending entry fill What / Why-Logic / Decisions / "
        "Agent, add the semantic relations (implements, touches, driven_by, fixes), set "
        "enriched: true, then rebuild the graph. After that you may stop."
    )
