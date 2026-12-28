"""Shared emitter helpers: skill copy + render, vendor copy, shim copy, JSON writer."""
from __future__ import annotations

import json
import os
import shutil

from neutralize import neutralize_body, render_skill

_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".DS_Store")


def _read_text(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (UnicodeDecodeError, ValueError):
        return None


def copy_skill(skill: dict, dest_dir: str, target: str, skill_name: str) -> None:
    """Copy a skill's bundled files (text templates neutralized per target) and write its
    rendered SKILL.md. For the Claude target neutralization is identity, so files are
    byte-preserved."""
    os.makedirs(dest_dir, exist_ok=True)
    for base, dirs, files in os.walk(skill["path"]):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        rel = os.path.relpath(base, skill["path"])
        outdir = dest_dir if rel == "." else os.path.join(dest_dir, rel)
        os.makedirs(outdir, exist_ok=True)
        for f in sorted(files):
            if (rel == "." and f == "SKILL.md") or f == ".DS_Store" or f.endswith((".pyc", ".pyo")):
                continue
            src = os.path.join(base, f)
            dst = os.path.join(outdir, f)
            text = _read_text(src)
            if text is None:
                shutil.copy2(src, dst)
                continue
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(neutralize_body(text, target))
            if os.access(src, os.X_OK):  # preserve exec bit (e.g. post-commit)
                os.chmod(dst, 0o755)
    md = _read_text(os.path.join(skill["path"], "SKILL.md"))
    with open(os.path.join(dest_dir, "SKILL.md"), "w", encoding="utf-8") as fh:
        fh.write(render_skill(md, target, skill_name))


def copy_vendor(root: str, dist: str) -> None:
    shutil.copytree(os.path.join(root, "vendor"), os.path.join(dist, "vendor"), ignore=_IGNORE)


def copy_shim(root: str, dist: str) -> None:
    bindir = os.path.join(dist, "bin")
    os.makedirs(bindir, exist_ok=True)
    dst = os.path.join(bindir, "pxcore-mcp")
    shutil.copy2(os.path.join(root, "src", "bin", "pxcore-mcp"), dst)
    os.chmod(dst, 0o755)


def write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)
        fh.write("\n")


def write_text(path: str, text: str, *, executable: bool = False) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    if executable:
        os.chmod(path, 0o755)


def hosted_servers(src: dict, key: str = "url") -> dict:
    """The MCP servers reached by address (nothing runs here). `key` is what the harness calls it."""
    kind = {"type": "http"} if key == "url" else {}
    return {s["name"]: {**kind, key: s["url"]} for s in src["mcp"]["servers"] if "url" in s}


def copy_hook_files(src: dict, dist: str, target: str) -> str:
    """Copy the dev-log hook core + this target's Stop wrapper into dist/<t>/hooks/.
    Returns the wrapper filename for the emitter to reference in hooks.json."""
    spec = src["hooks"]["hooks"][0]
    src_hooks = os.path.join(src["src"], "hooks")
    hd = os.path.join(dist, "hooks")
    os.makedirs(hd, exist_ok=True)
    shutil.copy2(os.path.join(src_hooks, spec["core"]), os.path.join(hd, spec["core"]))
    wrapper = spec["wrappers"][target]
    dst = os.path.join(hd, wrapper)
    shutil.copy2(os.path.join(src_hooks, wrapper), dst)
    os.chmod(dst, 0o755)
    return wrapper
