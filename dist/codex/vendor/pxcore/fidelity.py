from __future__ import annotations
from pxcore.types import BlockLabel, ModelProfile

def is_safe_to_image(label: BlockLabel, profile: ModelProfile) -> tuple:
    if label.fidelity_class == 'exact':
        return (False, 'exact-fidelity content stays text (it must be reproduced exactly)')
    if label.role == 'edit_target':
        return (False, 'edit-target content stays text (a misread character becomes a wrong edit)')
    cls = label.fidelity_class
    score = profile.fidelity(cls)
    if score < profile.fidelity_floor:
        return (False, f"model '{profile.model_id}' {cls} fidelity {score:.2f} is below its floor {profile.fidelity_floor:.2f} - not proven safe, staying text")
    return (True, f'{cls} fidelity {score:.2f} >= floor {profile.fidelity_floor:.2f}')
