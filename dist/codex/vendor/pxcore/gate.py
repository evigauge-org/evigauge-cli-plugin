from __future__ import annotations
from pxcore.types import BlockLabel, ModelProfile
DEFAULT_SIZE_FLOOR_CHARS = 1500

def is_profitable(label: BlockLabel, profile: ModelProfile, text_len: int, *, size_floor_chars: int=DEFAULT_SIZE_FLOOR_CHARS) -> bool:
    if text_len < size_floor_chars:
        return False
    g = profile.geometry
    image_chars_per_token = 750.0 / max(1.0, float(g.cell_w * g.cell_h))
    text_chars_per_token = text_len / max(1, label.est_text_tokens)
    return image_chars_per_token > text_chars_per_token
