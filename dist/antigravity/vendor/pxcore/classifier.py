from __future__ import annotations
import re
from collections import Counter
from typing import Optional
from pxcore.renderer import extract_exact_spans
from pxcore.types import BlockHint, BlockLabel

def _line_shape(line: str) -> str:
    s = re.sub('\\d+', '#', line)
    s = re.sub('"[^"]*"', '""', s)
    s = re.sub('\\s+', ' ', s.strip())
    return s[:48]
_KEY_FIELD = re.compile('"(?:\\w*_?id|key|uuid|name|code)"\\s*:', re.I)

def _is_lookup(text: str) -> bool:
    lines = [ln for ln in text.split('\n') if ln.strip()]
    if len(lines) < 20:
        return False
    shapes = Counter((_line_shape(ln) for ln in lines))
    uniform = shapes.most_common(1)[0][1] / len(lines) > 0.5
    if not uniform:
        return False
    keyed = sum((1 for ln in lines if _KEY_FIELD.search(ln)))
    return keyed / len(lines) > 0.5

def _est_tokens(text: str) -> int:
    non_space = sum((1 for c in text if not c.isspace()))
    if non_space == 0:
        return 1
    alpha = sum((1 for c in text if c.isalpha()))
    non_alpha_ratio = (non_space - alpha) / non_space
    cpt = 4.0 - 1.4 * min(1.0, non_alpha_ratio / 0.45)
    return max(1, int(len(text) / cpt))
_CODE_MARKERS = re.compile('[{}();]|=>|::|def |class |function |import |const |return |</?\\w+>|^\\s*[#/*]', re.M)
_JSON_MARKERS = re.compile('^\\s*[\\[{].*[\\]}]\\s*$', re.S)
_LOG_MARKERS = re.compile('\\b(INFO|DEBUG|WARN|WARNING|ERROR|TRACE|FATAL)\\b|\\d{4}-\\d\\d-\\d\\d[ T]\\d\\d:\\d\\d')

def _density(text: str) -> str:
    if not text:
        return 'sparse'
    non_space = sum((1 for c in text if not c.isspace()))
    symbols = sum((1 for c in text if not c.isalnum() and (not c.isspace())))
    words = len(re.findall('[A-Za-z]{3,}', text))
    avg_word_gap = non_space / max(1, words)
    symbol_ratio = symbols / max(1, non_space)
    looks_code = bool(_CODE_MARKERS.search(text)) or bool(_JSON_MARKERS.match(text.strip()))
    looks_log = bool(_LOG_MARKERS.search(text))
    if looks_code or looks_log or symbol_ratio > 0.18 or (avg_word_gap < 3.2):
        return 'dense'
    return 'sparse'

def classify(text: str, hint: Optional[BlockHint]=None) -> BlockLabel:
    hint = hint or BlockHint()
    density = _density(text)
    exact_spans = tuple(extract_exact_spans(text))
    if hint.fidelity_class is not None:
        fidelity_class = hint.fidelity_class
    else:
        exact_chars = sum((len(s) for s in exact_spans))
        density_of_exact = exact_chars / max(1, len(text))
        if density_of_exact > 0.25:
            fidelity_class = 'exact'
        elif _is_lookup(text):
            fidelity_class = 'lookup'
        else:
            fidelity_class = 'gist'
    if hint.role is not None:
        role = hint.role
    else:
        role = 'read_only'
    return BlockLabel(density=density, fidelity_class=fidelity_class, role=role, est_text_tokens=_est_tokens(text), exact_spans=exact_spans)
