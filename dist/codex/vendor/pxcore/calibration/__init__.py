from __future__ import annotations
import json
import logging
import os
from dataclasses import replace
from typing import Dict, Optional, Set
from pxcore.types import Geometry, ModelProfile
_PROFILE_DIR = os.path.join(os.path.dirname(__file__), 'profiles')
UNKNOWN_FLOOR = 0.9
MIN_BATTERY = 2
_log = logging.getLogger('pxcore')
_warned: Set[str] = set()

def _still_proven(p: ModelProfile) -> ModelProfile:
    if p.battery_version >= MIN_BATTERY:
        return p
    if p.model_id not in _warned:
        _warned.add(p.model_id)
        _log.warning('pxcore: the saved check for %s is from an older, easier test, so compression is off for it. Run it again to calibrate this model.', p.model_id)
    return replace(p, fidelity_scores={k: 0.0 for k in p.fidelity_scores})

def _geom(d: Dict) -> Geometry:
    return Geometry(page_w=int(d['page_w']), page_h=int(d['page_h']), cell_w=int(d['cell_w']), cell_h=int(d['cell_h']), resample_cap=int(d['resample_cap']), pad=int(d.get('pad', 2)))

def _from_dict(d: Dict) -> ModelProfile:
    return ModelProfile(model_id=str(d['model_id']), geometry=_geom(d['geometry']), chars_per_vision_token=float(d['chars_per_vision_token']), fidelity_scores={k: float(v) for k, v in d['fidelity_scores'].items()}, fidelity_floor=float(d['fidelity_floor']), calibrated_at=str(d.get('calibrated_at', '')), battery_version=int(d.get('battery_version', 1)), source=str(d.get('source', 'prebaked')))

def to_dict(p: ModelProfile) -> Dict:
    g = p.geometry
    return {'model_id': p.model_id, 'geometry': {'page_w': g.page_w, 'page_h': g.page_h, 'cell_w': g.cell_w, 'cell_h': g.cell_h, 'resample_cap': g.resample_cap, 'pad': g.pad}, 'chars_per_vision_token': p.chars_per_vision_token, 'fidelity_scores': p.fidelity_scores, 'fidelity_floor': p.fidelity_floor, 'calibrated_at': p.calibrated_at, 'battery_version': p.battery_version, 'source': p.source}

def unknown_profile(model_id: str) -> ModelProfile:
    return ModelProfile(model_id=model_id, geometry=Geometry(1568, 728, 8, 8, 1568, 2), chars_per_vision_token=3.1, fidelity_scores={'exact': 0.0, 'gist': 0.0, 'lookup': 0.0}, fidelity_floor=UNKNOWN_FLOOR, source='prebaked')

def _local_dir() -> str:
    return os.path.join(os.path.expanduser('~'), '.pxcore', 'profiles')

def load_profile(model_id: str) -> ModelProfile:
    safe = model_id.replace('/', '_').replace(':', '_')
    local = os.path.join(_local_dir(), f'{safe}.json')
    if os.path.exists(local):
        try:
            return _still_proven(_from_dict(json.loads(open(local, encoding='utf-8').read())))
        except (OSError, ValueError, KeyError):
            pass
    prebaked = os.path.join(_PROFILE_DIR, f'{safe}.json')
    if os.path.exists(prebaked):
        try:
            return _from_dict(json.loads(open(prebaked, encoding='utf-8').read()))
        except (OSError, ValueError, KeyError):
            pass
    return unknown_profile(model_id)

def save_local_profile(p: ModelProfile) -> str:
    d = _local_dir()
    os.makedirs(d, exist_ok=True)
    safe = p.model_id.replace('/', '_').replace(':', '_')
    path = os.path.join(d, f'{safe}.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(to_dict(p), f, indent=2)
    return path
