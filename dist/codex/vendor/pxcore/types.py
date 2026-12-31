from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Tuple, Union
Density = Literal['dense', 'sparse']
FidelityClass = Literal['exact', 'gist', 'lookup']
Role = Literal['edit_target', 'read_only']

@dataclass(frozen=True)
class BlockHint:
    fidelity_class: Optional[FidelityClass] = None
    role: Optional[Role] = None
    is_code: Optional[bool] = None

@dataclass(frozen=True)
class BlockLabel:
    density: Density
    fidelity_class: FidelityClass
    role: Role
    est_text_tokens: int
    exact_spans: Tuple[str, ...] = ()

@dataclass(frozen=True)
class Geometry:
    page_w: int
    page_h: int
    cell_w: int
    cell_h: int
    resample_cap: int
    pad: int = 2

    @property
    def cols(self) -> int:
        return max(1, (self.page_w - 2 * self.pad) // self.cell_w)

    @property
    def rows(self) -> int:
        return max(1, (self.page_h - 2 * self.pad) // self.cell_h)

@dataclass(frozen=True)
class ModelProfile:
    model_id: str
    geometry: Geometry
    chars_per_vision_token: float
    fidelity_scores: Dict[str, float]
    fidelity_floor: float
    calibrated_at: str = ''
    battery_version: int = 1
    source: Literal['prebaked', 'local', 'provisional'] = 'prebaked'

    def fidelity(self, cls: FidelityClass) -> float:
        return float(self.fidelity_scores.get(cls, 0.0))

@dataclass(frozen=True)
class Rendered:
    png: bytes
    factsheet: str
    width: int
    height: int
    est_image_tokens: int

@dataclass(frozen=True)
class KeepText:
    reason: str
    label: Optional[BlockLabel] = None

@dataclass(frozen=True)
class ImageWithFactsheet:
    png: bytes
    factsheet: str
    saved_tokens: int
    width: int
    height: int
    label: Optional[BlockLabel] = None
Decision = Union[KeepText, ImageWithFactsheet]

@dataclass(frozen=True)
class Probe:
    probe_id: str
    fidelity_class: FidelityClass
    png: bytes
    prompt: str
    expected: str
    scorer: Literal['exact', 'numeric', 'keyword_overlap'] = 'exact'

@dataclass
class ProbeResult:
    probe_id: str
    fidelity_class: FidelityClass
    passed: bool
