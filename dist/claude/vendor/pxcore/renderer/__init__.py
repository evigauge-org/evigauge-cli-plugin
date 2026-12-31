# pxcore/renderer/ — deterministic text -> PNG, pure standard library.
#
# render() lays monospace glyphs onto a greyscale page at the profile's geometry, clamps to
# the resample cap (so we never pay for pixels the model won't ingest), and — when imaging a
# reference block — pulls any embedded EXACT spans (ids, paths, hashes) out into a verbatim
# text factsheet that travels beside the image. The picture carries the bulk; the factsheet
# carries the things a vision model must not be trusted to reproduce.
from __future__ import annotations

import re
from typing import List, Tuple

from pxcore.renderer import png as pngmod
from pxcore.renderer.chars import drawable, note_tokens, why_not_drawable  # noqa: F401
from pxcore.renderer.font import CELL, glyph_bitmap
from pxcore.types import Geometry, Rendered

_INK, _BG = 0, 255            # black text on white — maximum contrast for a vision encoder


# --- exact-span extraction (the factsheet) ----------------------------------
# These are the token classes a vision channel silently confabulates. Anything matching goes
# to the factsheet as verbatim text even when the surrounding block is imaged.
_EXACT_PATTERNS = [
    re.compile(r"\b[0-9a-fA-F]{8,}\b"),                      # hex ids / hashes
    re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
               r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),         # UUID
    re.compile(r"(?:[A-Za-z]:)?[/\\][\w.\-/\\]+\.\w+"),      # file paths
    re.compile(r"\b[A-Z][A-Z0-9_]{2,}\b"),                   # ERROR_CODES / CONSTS
    re.compile(r":\d+:\d+|:\d+\b"),                          # line:col refs
]


def extract_exact_spans(text: str, limit: int = 200) -> List[str]:
    seen: List[str] = []
    for pat in _EXACT_PATTERNS:
        for m in pat.findall(text):
            s = m if isinstance(m, str) else m[0]
            if s and s not in seen:
                seen.append(s)
                if len(seen) >= limit:
                    return seen
    return seen


def build_factsheet(text: str) -> str:
    spans = extract_exact_spans(text)
    if not spans:
        return ""
    return "Exact identifiers (verbatim, not in the image):\n" + "\n".join(spans)


# --- layout + raster --------------------------------------------------------

def _wrap(text: str, cols: int) -> List[str]:
    """Lines of at most `cols` characters, broken between words: a word torn across two lines is
    the easiest thing on a page to misread. Only the one space at the break is not drawn."""
    out: List[str] = []
    for line in text.replace("\t", "    ").split("\n"):
        if not line:
            out.append("")
            continue
        while len(line) > cols:
            k = line.rfind(" ", 1, cols + 1)
            if k < cols // 2:                     # no space near the end: cut a very long word
                out.append(line[:cols])
                line = line[cols:]
            else:
                out.append(line[:k])
                line = line[k + 1:]
        out.append(line)
    return out


def _clamp_geometry(g: Geometry, rows_needed: int, cols_needed: int) -> Geometry:
    """Size the page to the CONTENT in BOTH dimensions (not a fixed page), clamped to the
    resample cap. Blank pixels are paid for the same as inked ones, so a block of narrow lines
    must not pay for a full-width page, and a short block must not pay for a full-height one.
    Rendering above the cap pays for pixels the model never ingests, so both edges are bounded."""
    needed_h = max(g.cell_h + 2 * g.pad, rows_needed * g.cell_h + 2 * g.pad)
    needed_w = max(g.cell_w + 2 * g.pad, cols_needed * g.cell_w + 2 * g.pad)
    page_h = min(needed_h, g.resample_cap)
    page_w = min(needed_w, g.page_w, g.resample_cap)
    return Geometry(page_w, page_h, g.cell_w, g.cell_h, g.resample_cap, g.pad)


def _max_rows(geometry: Geometry) -> int:
    return max(1, (geometry.resample_cap - 2 * geometry.pad) // geometry.cell_h)


def _drawn_rows(text: str, geometry: Geometry) -> int:
    return len(_wrap(drawable(text).text, geometry.cols))


def fits_one_page(text: str, geometry: Geometry) -> bool:
    """Does the whole block fit one capped page? If not, the caller must keep it as text OR
    paginate it (see paginate) — silently truncating imaged content would drop data with no
    error, the exact failure this product exists to avoid."""
    return _drawn_rows(text, geometry) <= _max_rows(geometry)


def paginate(text: str, geometry: Geometry) -> List[str]:
    """Split a block into page-sized text chunks, each guaranteed to fit ONE capped page.

    Wrapping-aware: the block is wrapped to the page width first, then its rows are grouped
    into pages of at most _max_rows(geometry) rows. A block that already fits one page returns
    [text] unchanged (so the single-page path stays byte-identical — cache-safe). This is what
    lets an oversized block image across MULTIPLE pages instead of falling to keep-text: every
    row lands on exactly one page, so there is no silent truncation. Each returned chunk, when
    re-wrapped by render() at the same width, is a no-op re-wrap and therefore fits_one_page."""
    mr = _max_rows(geometry)
    if drawable(text).text != text:
        return _paginate_raw(text, geometry, mr)
    lines = _wrap(text, geometry.cols)
    if len(lines) <= mr:
        return [text]
    return ["\n".join(lines[i:i + mr]) for i in range(0, len(lines), mr)]


def _paginate_raw(text: str, geometry: Geometry, max_rows: int) -> List[str]:
    """Pages for text the font cannot draw as it stands. Each page is an exact slice of the
    ORIGINAL text (joined, they equal the input), cut at line ends or between words so no word
    is torn in half and its exact spelling can still be listed."""
    if _drawn_rows(text, geometry) <= max_rows:
        return [text]
    budget = max_rows - 1                         # a page ending in a newline draws one more row
    pages: List[str] = []
    page, used = "", 0
    for line in text.splitlines(keepends=True):
        while line:
            left = budget - used
            need = _drawn_rows(line.rstrip("\r\n"), geometry)
            if need <= left:
                page, used, line = page + line, used + need, ""
                continue
            words = re.findall(r"[^ ]* +|[^ ]+$", line)
            lo, hi = 0, len(words) - 1            # most whole words that fit in what is left
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if left > 0 and _drawn_rows("".join(words[:mid]), geometry) <= left:
                    lo = mid
                else:
                    hi = mid - 1
            cut = len("".join(words[:lo]))
            if not cut and not page:              # one word longer than a page
                cut = max(1, budget * geometry.cols // 3)
            pages.append(page + line[:cut])
            page, used, line = "", 0, line[cut:]
    if page:
        pages.append(page)
    return pages


def _blank_page(w: int, h: int) -> List[bytearray]:
    return [bytearray([_BG] * w) for _ in range(h)]


def _draw_char(page: List[bytearray], ch: str, x0: int, y0: int,
               cell_w: int, cell_h: int, page_w: int, page_h: int) -> None:
    bmp = glyph_bitmap(ch)                        # 8x8 of 0/1
    # Whole-number letter sizes only. Cell pixels left over become space between letters and
    # rows, which models read better than letters stretched unevenly to fill the cell.
    sx = cell_w / CELL if cell_w < CELL else cell_w // CELL
    sy = cell_h / CELL if cell_h < CELL else cell_h // CELL
    for gy in range(CELL):
        for gx in range(CELL):
            if not bmp[gy][gx]:
                continue
            # nearest-neighbour scale, no anti-alias, on purpose
            for py in range(int(gy * sy), int((gy + 1) * sy) or int(gy * sy) + 1):
                yy = y0 + py
                if yy < 0 or yy >= page_h:
                    continue
                rowbuf = page[yy]
                for px in range(int(gx * sx), int((gx + 1) * sx) or int(gx * sx) + 1):
                    xx = x0 + px
                    if 0 <= xx < page_w:
                        rowbuf[xx] = _INK


def _tokens_for(w: int, h: int) -> int:
    """Anthropic's documented image-token estimate: ~ (width_px * height_px) / 750. This is
    the real billed cost of the image, and it is what makes the savings figure honest — a
    picture is not free, and the gate only wins when the text it replaces costs more."""
    return max(1, round((w * h) / 750.0))


def render(text: str, geometry: Geometry, *, with_factsheet: bool = True) -> Rendered:
    cols = geometry.cols
    drawn = drawable(text)
    lines = _wrap(drawn.text, cols)
    longest = max((len(ln) for ln in lines), default=1)
    g = _clamp_geometry(geometry, len(lines), longest)
    page = _blank_page(g.page_w, g.page_h)

    max_rows = g.rows
    for r, line in enumerate(lines[:max_rows]):
        y0 = g.pad + r * g.cell_h
        for c, ch in enumerate(line):
            if ch == " ":
                continue
            x0 = g.pad + c * g.cell_w
            _draw_char(page, ch, x0, y0, g.cell_w, g.cell_h, g.page_w, g.page_h)

    png_bytes = pngmod.encode_gray8(g.page_w, g.page_h, page)
    factsheet = build_factsheet(text) if with_factsheet else ""
    if with_factsheet and drawn.note:
        factsheet = "\n".join(s for s in (factsheet, drawn.note) if s)
    return Rendered(png=png_bytes, factsheet=factsheet, width=g.page_w, height=g.page_h,
                    est_image_tokens=_tokens_for(g.page_w, g.page_h) + note_tokens(drawn.note))
