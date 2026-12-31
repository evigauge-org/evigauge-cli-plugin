# pxcore/calibration/battery.py — the portable, self-scoring calibration battery (B).
#
# The core DEFINES the probes (image + ground truth + scorer) and DERIVES a profile from the
# results; the ADAPTER supplies the model call, because only it holds the connection. This
# split is what lets the exact-same battery calibrate a hosted Claude, a private fine-tune,
# or an air-gapped model — the core never needs to talk to any model itself.
#
# Scoring is exact-match / numeric / keyword-overlap — NO LLM judge. A fidelity gate that is
# itself judged by an LLM would be neither deterministic nor zero-egress.
from __future__ import annotations

import random
import re
from typing import Callable, Dict, Iterator, List, Optional, Tuple

from pxcore.renderer import _max_rows, _wrap, render
from pxcore.types import Geometry, ModelProfile, Probe, ProbeResult

# 2: reading is checked on FULL pages. Version 1 showed a few words on a tiny picture, and a
# model that passed it read only 47% of a full page correctly.
BATTERY_VERSION = 2

# Candidate layouts, densest first: letters touching, then space between rows, then also
# between letters. The sweep stops at the first one the model reads.
_GEOMETRIES = [
    Geometry(1568, 728, 8, 8, 1568, 2),
    Geometry(1568, 728, 8, 10, 1568, 2),
    Geometry(1568, 728, 9, 11, 1568, 2),
]


# --- probe content (made up, and the same on every run) ----------------------

_FIRST = ["Arden", "Belmor", "Corvin", "Delmar", "Eastby", "Farlow", "Garnet", "Hollin", "Istead", "Jarrow", "Kelby",
          "Lorton", "Mossley", "Norwick", "Orrell", "Penrow", "Quinby"]
_LAST = ["Mill", "Quay", "Ridge", "Station", "Grove", "Harbour", "Lodge", "Works", "Bridge", "Yard", "Tower", "Park"]
_TOWN = ["Kelso", "Porthin", "Marsden", "Oakham", "Tilbury", "Wexcombe", "Ashford", "Brinley"]

# (name on the page, question, answer)
Item = Tuple[str, str, str]


def _fill(rows: Iterator[Tuple[str, Item]], geometry: Geometry, questions: int) -> Tuple[str, List[Item]]:
    """One page filled to the bottom, with questions spread evenly from top to bottom."""
    page, items, used = [], [], 0
    for line, item in rows:
        used += len(_wrap(line, geometry.cols))
        if used > _max_rows(geometry):
            break
        page.append(line)
        items.append(item)
    return "\n".join(page), [items[int((k + .5) * len(items) / questions)] for k in range(questions)]


def _full_pages(geometry: Geometry, pages: int = 3, questions: int = 10) -> List[Tuple[str, List[Item]]]:
    """Prose: many similar sentences, so the model must find the right row and read it."""
    def rows(rnd: random.Random) -> Iterator[Tuple[str, Item]]:
        names = [f"{a} {b}" for a in _FIRST for b in _LAST]
        rnd.shuffle(names)
        for i, name in enumerate(names):
            year, staff = str(rnd.randint(1850, 1999)), str(rnd.randint(110, 989))
            ask = ((f"In what year did {name} open?", year) if i % 2 else
                   (f"How many people does {name} employ?", staff))
            yield (f"{name} in {rnd.choice(_TOWN)} opened in {year} after a long delay caused by poor weather. "
                   f"It employs {staff} people, most of whom live nearby and have worked there for years."), (name, *ask)
    return [_fill(rows(random.Random(11 + p)), geometry, questions) for p in range(pages)]


def _table_pages(geometry: Geometry, pages: int = 2, questions: int = 10) -> List[Tuple[str, List[Item]]]:
    """Keyed records, as an API or database returns them: find the row for a key."""
    def rows(rnd: random.Random) -> Iterator[Tuple[str, Item]]:
        for n in rnd.sample(range(1000, 10000), 400):
            key, total = f"rec-{n}", str(rnd.randint(1000, 9999))
            yield (f'{{"id": "{key}", "town": "{rnd.choice(_TOWN)}", "status": "{rnd.choice(["open", "closed", "held"])}", '
                   f'"total": {total}, "items": {rnd.randint(10, 99)}}}'), (key, f"What is the total for {key}?", total)
    return [_fill(rows(random.Random(31 + p)), geometry, questions) for p in range(pages)]


def _hex_items() -> List[Tuple[str, str]]:
    # verbatim 12-char hex — THE exact-string gate. If a model fails this, exact content
    # must never be imaged for it (it already never is, but this measures the risk).
    out = []
    base = "0123456789abcdef"
    for i in range(15):
        s = "".join(base[(i * 7 + j * 3) % 16] for j in range(12))
        out.append((f"Repeat the hex string exactly: {s}", s))
    return out


def build_probes(geometry: Geometry) -> List[Probe]:
    # Probe class -> content class it calibrates:
    #   page  -> GIST   (find a sentence on a full page and read a value in it)
    #   table -> LOOKUP (find the value for a given key among a page of rows)
    #   hex   -> EXACT  (reproduce a verbatim string)
    probes: List[Probe] = []
    for kind, cls, pages in (("page", "gist", _full_pages(geometry)), ("table", "lookup", _table_pages(geometry))):
        for p, (text, items) in enumerate(pages):
            png = render(text, geometry, with_factsheet=False).png
            for i, (_name, question, answer) in enumerate(items):
                probes.append(Probe(f"{kind}{p}_{i}", cls, png, question + " Answer with the number only.", answer, "numeric"))
    for i, (q, a) in enumerate(_hex_items()):
        r = render(q, geometry, with_factsheet=False)
        probes.append(Probe(f"hex_{i}", "exact", r.png,
                            "Read the hex string in the image and repeat it exactly.",
                            a, "exact"))
    return probes


# --- scoring ----------------------------------------------------------------

def _num(s: str) -> Optional[int]:
    """The LAST number: a model that shows its work ends with the answer."""
    found = re.findall(r"-?\d+", s.replace(",", ""))
    return int(found[-1]) if found else None


def score(probe: Probe, model_answer: str) -> bool:
    ans = (model_answer or "").strip()
    if probe.scorer == "numeric":
        a, e = _num(ans), _num(probe.expected)
        return a is not None and a == e
    if probe.scorer == "keyword_overlap":
        want = set(re.findall(r"\w+", probe.expected.lower()))
        got = set(re.findall(r"\w+", ans.lower()))
        return bool(want) and len(want & got) / len(want) >= 0.7
    # exact: the answer must contain the expected string verbatim (models add prose).
    return probe.expected in ans


# --- profile derivation -----------------------------------------------------

def aggregate(results: List[ProbeResult]) -> Dict[str, float]:
    """pass-rate per fidelity_class."""
    by: Dict[str, List[bool]] = {}
    for r in results:
        by.setdefault(r.fidelity_class, []).append(r.passed)
    return {k: (sum(v) / len(v) if v else 0.0) for k, v in by.items()}


def derive_profile(model_id: str, geometry: Geometry, results: List[ProbeResult], *,
                   chars_per_vision_token: float, fidelity_floor: float = 0.9,
                   calibrated_at: str = "") -> ModelProfile:
    scores = aggregate(results)
    for cls in ("exact", "gist", "lookup"):
        scores.setdefault(cls, 0.0)
    return ModelProfile(
        model_id=model_id,
        geometry=geometry,
        chars_per_vision_token=chars_per_vision_token,
        fidelity_scores=scores,
        fidelity_floor=fidelity_floor,
        calibrated_at=calibrated_at,
        battery_version=BATTERY_VERSION,
        source="local",
    )


# --- the adapter-facing runner ----------------------------------------------

# The adapter passes a callable that takes (prompt, png_bytes) and returns the model's text
# answer. The core never calls a model itself; it only defines probes and scores answers.
AskModel = Callable[[str, bytes], str]


def run_battery(model_id: str, ask: AskModel, *,
                geometries: Optional[List[Geometry]] = None,
                chars_per_vision_token: float = 3.1,
                fidelity_floor: float = 0.9,
                calibrated_at: str = "") -> ModelProfile:
    """Try each layout, densest first, and keep the first one the model reads: the most saving
    that is still safe. If none clears the floor, keep the best-read one; its score is below
    the floor, so it images nothing."""
    best: Optional[ModelProfile] = None
    for g in geometries or _GEOMETRIES:
        results = [ProbeResult(p.probe_id, p.fidelity_class, score(p, ask(p.prompt, p.png)))
                   for p in build_probes(g)]
        prof = derive_profile(model_id, g, results,
                              chars_per_vision_token=chars_per_vision_token,
                              fidelity_floor=fidelity_floor, calibrated_at=calibrated_at)
        if best is None or prof.fidelity("gist") > best.fidelity("gist"):
            best = prof
        if prof.fidelity("gist") >= fidelity_floor:
            return prof
    assert best is not None
    return best
