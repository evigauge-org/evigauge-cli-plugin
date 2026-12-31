from __future__ import annotations
from typing import List, Optional
from pxcore import gate as _gate
from pxcore.classifier import classify
from pxcore.drift import DriftMonitor
from pxcore.fidelity import is_safe_to_image
from pxcore.meter import Meter
from pxcore.renderer import render
from pxcore.renderer import fits_one_page as _fits_one_page
from pxcore.renderer import paginate as _paginate
from pxcore.renderer import why_not_drawable as _why_not_drawable
from pxcore.types import BlockHint, BlockLabel, Decision, Geometry, ImageWithFactsheet, KeepText, ModelProfile, Rendered
__all__ = ['decide', 'decide_paged', 'classify', 'render', 'Meter', 'DriftMonitor', 'BlockHint', 'BlockLabel', 'Decision', 'Geometry', 'ImageWithFactsheet', 'KeepText', 'ModelProfile', 'Rendered', 'to_anthropic', 'to_openai', 'to_gemini', 'compress_anthropic', 'compress_openai', 'compress_openai_responses', 'compress_gemini']
__version__ = '0.1.0'
DEFAULT_MAX_PAGES = 16

def __getattr__(name: str):
    if name in ('to_anthropic', 'to_openai', 'to_gemini', 'compress_anthropic', 'compress_openai', 'compress_openai_responses', 'compress_gemini'):
        from pxcore import integrations
        return getattr(integrations, name)
    raise AttributeError(f"module 'pxcore' has no attribute {name!r}")

def decide(block: str, profile: ModelProfile, *, hint: Optional[BlockHint]=None, meter: Optional[Meter]=None, drift: Optional[DriftMonitor]=None) -> Decision:
    label = classify(block, hint)
    if not _gate.is_profitable(label, profile, len(block)):
        return _keep(meter, profile, label, 'not a token win (sparse or below size floor)')
    safe, reason = is_safe_to_image(label, profile)
    if not safe:
        return _keep(meter, profile, label, reason)
    if drift is not None and drift.is_demoted(profile.model_id, label.fidelity_class, profile.fidelity_floor):
        return _keep(meter, profile, label, f'{label.fidelity_class} fidelity has drifted below floor - demoted to text')
    undrawable = _why_not_drawable(block)
    if undrawable:
        return _keep(meter, profile, label, undrawable)
    if not _fits_one_page(block, profile.geometry):
        return _keep(meter, profile, label, 'too large for one page at the resample cap - staying text (no silent truncation)')
    r: Rendered = render(block, profile.geometry, with_factsheet=True)
    saved = label.est_text_tokens - r.est_image_tokens
    if saved <= 0:
        return _keep(meter, profile, label, 'compressing would not reduce tokens for this content')
    if meter is not None:
        meter.record(model_id=profile.model_id, decision='image', text_tokens=label.est_text_tokens, image_tokens=r.est_image_tokens, saved=saved, reason=reason)
    return ImageWithFactsheet(png=r.png, factsheet=r.factsheet, saved_tokens=saved, width=r.width, height=r.height, label=label)

def decide_paged(block: str, profile: ModelProfile, *, hint: Optional[BlockHint]=None, meter: Optional[Meter]=None, drift: Optional[DriftMonitor]=None, max_pages: int=DEFAULT_MAX_PAGES) -> List[Decision]:
    pages = _paginate(block, profile.geometry)
    if len(pages) <= 1:
        return [decide(block, profile, hint=hint, meter=meter, drift=drift)]
    if max_pages and len(pages) > max_pages:
        return [_keep(meter, profile, classify(block, hint), f'block needs {len(pages)} pages (> cap {max_pages}) - staying text (no silent truncation)')]
    return [decide(pg, profile, hint=hint, meter=meter, drift=drift) for pg in pages]

def _keep(meter: Optional[Meter], profile: ModelProfile, label: BlockLabel, reason: str) -> KeepText:
    if meter is not None:
        meter.record(model_id=profile.model_id, decision='text', text_tokens=label.est_text_tokens, image_tokens=0, saved=0, reason=reason)
    return KeepText(reason=reason, label=label)
