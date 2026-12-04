#!/usr/bin/env python3
"""Generator: canonical src/ + vendor/ -> dist/<target>/ for each harness.

Usage:
  python build/build.py build     # (re)generate dist/ for every available target
  python build/build.py --check   # build to a temp dir, diff against committed dist/, nonzero on drift

A target is any module in build/targets/ exposing emit(src, dist_dir). stdlib only.
"""
from __future__ import annotations

import filecmp
import importlib
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
DIST = os.path.join(ROOT, "dist")
sys.path.insert(0, HERE)


def _slug(dirname: str) -> str:
    return dirname[len("evigauge-"):] if dirname.startswith("evigauge-") else dirname


def load_src() -> dict:
    meta = json.load(open(os.path.join(SRC, "plugin.meta.json")))
    mcp = json.load(open(os.path.join(SRC, "mcp", "servers.json")))
    hooks = json.load(open(os.path.join(SRC, "hooks", "spec.json")))
    skills = []
    sdir = os.path.join(SRC, "skills")
    for name in sorted(os.listdir(sdir)):
        p = os.path.join(sdir, name)
        if os.path.isdir(p):
            skills.append({"dir": name, "slug": _slug(name), "path": p})
    return {"meta": meta, "mcp": mcp, "hooks": hooks, "skills": skills, "src": SRC, "root": ROOT}


def available_targets() -> list:
    tdir = os.path.join(HERE, "targets")
    return sorted(f[:-3] for f in os.listdir(tdir)
                  if f.endswith(".py") and not f.startswith("_"))


def build_target(target: str, dest_root: str) -> None:
    mod = importlib.import_module(f"targets.{target}")
    dd = os.path.join(dest_root, target)
    if os.path.exists(dd):
        shutil.rmtree(dd)
    os.makedirs(dd)
    mod.emit(load_src(), dd)


def build_all(dest_root: str = DIST) -> list:
    targets = available_targets()
    for t in targets:
        build_target(t, dest_root)
    return targets


def _diff(a: str, b: str) -> list:
    """Paths that differ between two trees, compared by CONTENT (mtime-insensitive)."""
    out = []
    for base, _, files in os.walk(a):
        rel = os.path.relpath(base, a)
        rel = "" if rel == "." else rel
        for f in files:
            pb = os.path.join(b, rel, f)
            if not os.path.exists(pb):
                out.append(os.path.join(rel, f) + " (missing in fresh build)")
            elif not filecmp.cmp(os.path.join(base, f), pb, shallow=False):
                out.append(os.path.join(rel, f))
    for base, _, files in os.walk(b):
        rel = os.path.relpath(base, b)
        rel = "" if rel == "." else rel
        for f in files:
            if not os.path.exists(os.path.join(a, rel, f)):
                out.append(os.path.join(rel, f) + " (extra in fresh build)")
    return out


def check() -> int:
    targets = available_targets()
    with tempfile.TemporaryDirectory() as tmp:
        build_all(tmp)
        drift = []
        for t in targets:
            committed = os.path.join(DIST, t)
            fresh = os.path.join(tmp, t)
            if not os.path.isdir(committed):
                drift.append(f"{t}: dist/{t} missing (run build)")
                continue
            d = _diff(committed, fresh)
            drift += [f"{t}/{p}" for p in d]
    if drift:
        sys.stderr.write("dist/ drift — run `python build/build.py build`:\n  "
                         + "\n  ".join(drift) + "\n")
        return 1
    print("dist/ is up to date")
    return 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "build"
    if mode == "--check":
        sys.exit(check())
    built = build_all()
    print("built:", ", ".join(built))
