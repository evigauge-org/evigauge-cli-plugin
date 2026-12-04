import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "src", "hooks")
sys.path.insert(0, HOOKS)

from devlog_core import pending_nudge  # noqa: E402


def _repo_with_entry(tmp_path, enriched):
    e = tmp_path / ".evigauge" / "devlog" / "entries"
    e.mkdir(parents=True)
    (e / "cmt_abc.md").write_text(
        f"---\nid: cmt_abc\ntype: commit\nenriched: {enriched}\n---\nbody\n")
    return str(tmp_path)


def test_pending_nudge_detects_unenriched(tmp_path):
    assert pending_nudge(_repo_with_entry(tmp_path, "false")) is not None


def test_pending_nudge_none_when_all_enriched(tmp_path):
    assert pending_nudge(_repo_with_entry(tmp_path, "true")) is None


def test_pending_nudge_none_without_devlog(tmp_path):
    assert pending_nudge(str(tmp_path)) is None


def _run(name, payload):
    return subprocess.run([sys.executable, os.path.join(HOOKS, name)],
                          input=json.dumps(payload), capture_output=True, text=True)


def test_codex_wrapper_valid_json_and_blocks(tmp_path):
    repo = _repo_with_entry(tmp_path, "false")
    out = _run("codex.py", {"cwd": repo, "stop_hook_active": False})
    assert out.returncode == 0, out.stderr
    d = json.loads(out.stdout)
    assert d.get("decision") == "block" and d.get("reason")


def test_codex_wrapper_noop_when_active(tmp_path):
    repo = _repo_with_entry(tmp_path, "false")
    out = _run("codex.py", {"cwd": repo, "stop_hook_active": True})
    assert json.loads(out.stdout) == {}  # never re-prompt in a loop


def test_antigravity_wrapper_gates_on_termination(tmp_path):
    repo = _repo_with_entry(tmp_path, "false")
    out = _run("antigravity.py", {"cwd": repo, "terminationReason": "USER_CANCELED"})
    assert json.loads(out.stdout) == {}


def test_antigravity_wrapper_nudges_on_normal_finish(tmp_path):
    repo = _repo_with_entry(tmp_path, "false")
    out = _run("antigravity.py",
               {"cwd": repo, "terminationReason": "NO_TOOL_CALL", "continuationActive": False})
    d = json.loads(out.stdout)
    assert d.get("decision") == "continue" and d.get("reason")
