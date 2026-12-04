"""Shared emitter helpers: skill copy + render, vendor copy, shim copy, JSON writer."""
from __future__ import annotations

import json
import os
import shutil

from neutralize import render_skill

_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".DS_Store")


def copy_skill(skill: dict, dest_dir: str, target: str, skill_name: str) -> None:
    """Copy a skill's bundled files verbatim and write its rendered SKILL.md."""
    os.makedirs(dest_dir, exist_ok=True)
    for entry in sorted(os.listdir(skill["path"])):
        if entry == "SKILL.md":
            continue
        src = os.path.join(skill["path"], entry)
        dst = os.path.join(dest_dir, entry)
        if os.path.isdir(src):
            shutil.copytree(src, dst, ignore=_IGNORE)
        elif entry not in (".DS_Store",):
            shutil.copy2(src, dst)
    md = open(os.path.join(skill["path"], "SKILL.md"), encoding="utf-8").read()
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
