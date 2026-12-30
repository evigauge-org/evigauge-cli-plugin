# pxcore/renderer/chars.py — what to do with characters the bitmap font cannot draw.
#
# The font covers printable ASCII only. Every other character used to become the same hollow
# box, so "£30" and "€30" imaged identically and a Hindi page imaged as nothing at all. Now:
#   look-alike punctuation / odd spaces -> drawn as the plain ASCII form
#   accented Latin words                -> drawn unaccented, exact spelling sent as text
#   anything else                       -> a numbered marker is drawn, exact words sent as text
# The text half is `note`; it travels in the factsheet beside the image. Keep in lockstep with
# src/chars.ts in evigauge-pxcore-js.
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, NamedTuple, Optional

MAX_MARKERS = 999                 # markers are fixed width, so a page's size is predictable
MAX_MOVED_SHARE = 0.20            # above this the page is mostly markers: send it as text

_FOLD: Dict[int, str] = {}
for _chars, _plain in (("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-"),
                       ("\u2018\u2019\u201a\u201b\u2032\u02bb\u02bc", "'"),
                       ("\u201c\u201d\u201e\u201f\u2033", '"'),
                       ("\u2022\u00b7", "*"), ("\u2026", "..."),
                       # invisible: soft hyphen, zero-width characters, byte-order mark
                       ("\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff", "")):
    _FOLD.update((ord(c), _plain) for c in _chars)
_FOLD.update((c, "") for c in [*range(0x00, 0x09), *range(0x0e, 0x20), 0x7f])   # control codes

_SPACE = r"[\t\n\v\f\r \u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+"
_SPLIT = re.compile(f"({_SPACE})")
_EDGES = re.compile(r"""^([(\[{<"'\u2018\u201c]*)(.*?)([)\]}>"'.,;:!?\u2019\u201d]*)$""", re.S)
_MARKER = re.compile(r"\{#\d")
_COMBINING = re.compile(r"[\u0300-\u036f]")


class Drawable(NamedTuple):
    text: str          # ASCII only: exactly what is drawn
    note: str          # exact spellings the drawing lost, "" if none
    markers: int       # how many distinct markers were needed
    moved: int         # characters that are only in the note


def _spaces(s: str) -> str:
    s = re.sub(r"\r\n|[\r\v\f\u0085\u2028\u2029]", "\n", s)
    return re.sub(r"[^\n\t ]", " ", s)


def drawable(text: str) -> Drawable:
    out: List[str] = []
    accents: Dict[str, None] = {}
    markers: Dict[str, int] = {}
    moved = 0
    run: List[str] = []            # neighbouring words the font cannot draw, and their spaces

    def flush() -> None:
        nonlocal moved
        if not run:
            return
        tail = run.pop() if len(run) % 2 == 0 else ""
        lead, core, trail = _EDGES.match("".join(run)).groups()     # type: ignore[union-attr]
        n = markers.setdefault(core, len(markers) + 1)
        moved += len(core)
        out.append(f"{lead.translate(_FOLD)}{{#{n:03d}}}{trail.translate(_FOLD)}{_spaces(tail)}")
        run.clear()

    pieces = _SPLIT.split(text)    # word, space, word, space, ... word
    for i in range(0, len(pieces), 2):
        word, space = pieces[i], pieces[i + 1] if i + 1 < len(pieces) else ""
        plain = word.translate(_FOLD)
        if not plain.isascii():
            bare = _COMBINING.sub("", unicodedata.normalize("NFD", plain))
            if not bare.isascii():
                run += [word, space]
                if set(space) != {" "}:
                    flush()
                continue
            accents[_EDGES.match(word).group(2)] = None              # type: ignore[union-attr]
            plain = bare
        flush()
        out.append(plain + _spaces(space))
    flush()

    note: List[str] = []
    if accents:
        note.append("Accents are not drawn in the image. Exact spellings:\n" + "\n".join(accents))
    if markers:
        note.append("Exact text for the {#000} markers in the image:\n"
                    + "\n".join(f"{{#{n:03d}}} {s}" for s, n in markers.items()))
    return Drawable("".join(out), "\n".join(note), len(markers), moved)


def note_tokens(note: str) -> int:
    """Deliberately high: ~3 ASCII characters a token, one token per other character."""
    other = sum(1 for c in note if ord(c) > 127)
    return -(-(len(note) - other) // 3) + other


def why_not_drawable(text: str) -> Optional[str]:
    """A reason to keep this block as text, or None if drawing it loses nothing."""
    d = drawable(text)
    if not d.markers:
        return None
    if _MARKER.search(text):
        return "text already contains {#n} markers and characters the font cannot draw"
    if d.markers > MAX_MARKERS or d.moved > MAX_MOVED_SHARE * len(_SPLIT.sub("", text)):
        return "too many characters the font cannot draw - staying text"
    return None
