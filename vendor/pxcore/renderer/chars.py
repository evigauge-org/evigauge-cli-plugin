from __future__ import annotations
import re
import unicodedata
from typing import Dict, List, NamedTuple, Optional
MAX_MARKERS = 999
MAX_MOVED_SHARE = 0.2
_FOLD: Dict[int, str] = {}
for _chars, _plain in (('‐‑‒–—―−', '-'), ('‘’‚‛′ʻʼ', "'"), ('“”„‟″', '"'), ('•·', '*'), ('…', '...'), ('\xad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff', '')):
    _FOLD.update(((ord(c), _plain) for c in _chars))
_FOLD.update(((c, '') for c in [*range(0, 9), *range(14, 32), 127]))
_SPACE = '[\\t\\n\\v\\f\\r \\u0085\\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]+'
_SPLIT = re.compile(f'({_SPACE})')
_EDGES = re.compile('^([(\\[{<"\'\\u2018\\u201c]*)(.*?)([)\\]}>"\'.,;:!?\\u2019\\u201d]*)$', re.S)
_MARKER = re.compile('\\{#\\d')
_COMBINING = re.compile('[\\u0300-\\u036f]')

class Drawable(NamedTuple):
    text: str
    note: str
    markers: int
    moved: int

def _spaces(s: str) -> str:
    s = re.sub('\\r\\n|[\\r\\v\\f\\u0085\\u2028\\u2029]', '\n', s)
    return re.sub('[^\\n\\t ]', ' ', s)

def drawable(text: str) -> Drawable:
    out: List[str] = []
    accents: Dict[str, None] = {}
    markers: Dict[str, int] = {}
    moved = 0
    run: List[str] = []

    def flush() -> None:
        nonlocal moved
        if not run:
            return
        tail = run.pop() if len(run) % 2 == 0 else ''
        lead, core, trail = _EDGES.match(''.join(run)).groups()
        n = markers.setdefault(core, len(markers) + 1)
        moved += len(core)
        out.append(f'{lead.translate(_FOLD)}{{#{n:03d}}}{trail.translate(_FOLD)}{_spaces(tail)}')
        run.clear()
    pieces = _SPLIT.split(text)
    for i in range(0, len(pieces), 2):
        word, space = (pieces[i], pieces[i + 1] if i + 1 < len(pieces) else '')
        plain = word.translate(_FOLD)
        if not plain.isascii():
            bare = _COMBINING.sub('', unicodedata.normalize('NFD', plain))
            if not bare.isascii():
                run += [word, space]
                if set(space) != {' '}:
                    flush()
                continue
            accents[_EDGES.match(word).group(2)] = None
            plain = bare
        flush()
        out.append(plain + _spaces(space))
    flush()
    note: List[str] = []
    if accents:
        note.append('Accents are left out above. Exact spellings:\n' + '\n'.join(accents))
    if markers:
        note.append('Exact text for the {#000} markers above:\n' + '\n'.join((f'{{#{n:03d}}} {s}' for s, n in markers.items())))
    return Drawable(''.join(out), '\n'.join(note), len(markers), moved)

def note_tokens(note: str) -> int:
    other = sum((1 for c in note if ord(c) > 127))
    return -(-(len(note) - other) // 3) + other

def why_not_drawable(text: str) -> Optional[str]:
    d = drawable(text)
    if not d.markers:
        return None
    if _MARKER.search(text):
        return 'text already contains {#n} markers and characters that cannot be compressed'
    if d.markers > MAX_MARKERS or d.moved > MAX_MOVED_SHARE * len(_SPLIT.sub('', text)):
        return 'too many characters that cannot be compressed - staying text'
    return None
