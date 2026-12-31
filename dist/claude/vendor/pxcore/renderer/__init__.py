from __future__ import annotations
import re
from typing import List, Tuple
from pxcore.renderer import png as pngmod
from pxcore.renderer.chars import drawable, note_tokens, why_not_drawable
from pxcore.renderer.font import CELL, glyph_bitmap
from pxcore.types import Geometry, Rendered
_INK, _BG = (0, 255)
_EXACT_PATTERNS = [re.compile('\\b[0-9a-fA-F]{8,}\\b'), re.compile('\\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\\b'), re.compile('(?:[A-Za-z]:)?[/\\\\][\\w.\\-/\\\\]+\\.\\w+'), re.compile('\\b[A-Z][A-Z0-9_]{2,}\\b'), re.compile(':\\d+:\\d+|:\\d+\\b')]

def extract_exact_spans(text: str, limit: int=200) -> List[str]:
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
        return ''
    return 'Exact identifiers (verbatim):\n' + '\n'.join(spans)

def _wrap(text: str, cols: int) -> List[str]:
    out: List[str] = []
    for line in text.replace('\t', '    ').split('\n'):
        if not line:
            out.append('')
            continue
        while len(line) > cols:
            k = line.rfind(' ', 1, cols + 1)
            if k < cols // 2:
                out.append(line[:cols])
                line = line[cols:]
            else:
                out.append(line[:k])
                line = line[k + 1:]
        out.append(line)
    return out

def _clamp_geometry(g: Geometry, rows_needed: int, cols_needed: int) -> Geometry:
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
    return _drawn_rows(text, geometry) <= _max_rows(geometry)

def paginate(text: str, geometry: Geometry) -> List[str]:
    mr = _max_rows(geometry)
    if drawable(text).text != text:
        return _paginate_raw(text, geometry, mr)
    lines = _wrap(text, geometry.cols)
    if len(lines) <= mr:
        return [text]
    return ['\n'.join(lines[i:i + mr]) for i in range(0, len(lines), mr)]

def _paginate_raw(text: str, geometry: Geometry, max_rows: int) -> List[str]:
    if _drawn_rows(text, geometry) <= max_rows:
        return [text]
    budget = max_rows - 1
    pages: List[str] = []
    page, used = ('', 0)
    for line in text.splitlines(keepends=True):
        while line:
            left = budget - used
            need = _drawn_rows(line.rstrip('\r\n'), geometry)
            if need <= left:
                page, used, line = (page + line, used + need, '')
                continue
            words = re.findall('[^ ]* +|[^ ]+$', line)
            lo, hi = (0, len(words) - 1)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if left > 0 and _drawn_rows(''.join(words[:mid]), geometry) <= left:
                    lo = mid
                else:
                    hi = mid - 1
            cut = len(''.join(words[:lo]))
            if not cut and (not page):
                cut = max(1, budget * geometry.cols // 3)
            pages.append(page + line[:cut])
            page, used, line = ('', 0, line[cut:])
    if page:
        pages.append(page)
    return pages

def _blank_page(w: int, h: int) -> List[bytearray]:
    return [bytearray([_BG] * w) for _ in range(h)]

def _draw_char(page: List[bytearray], ch: str, x0: int, y0: int, cell_w: int, cell_h: int, page_w: int, page_h: int) -> None:
    bmp = glyph_bitmap(ch)
    sx = cell_w / CELL if cell_w < CELL else cell_w // CELL
    sy = cell_h / CELL if cell_h < CELL else cell_h // CELL
    for gy in range(CELL):
        for gx in range(CELL):
            if not bmp[gy][gx]:
                continue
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
    return max(1, round(w * h / 750.0))

def render(text: str, geometry: Geometry, *, with_factsheet: bool=True) -> Rendered:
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
            if ch == ' ':
                continue
            x0 = g.pad + c * g.cell_w
            _draw_char(page, ch, x0, y0, g.cell_w, g.cell_h, g.page_w, g.page_h)
    png_bytes = pngmod.encode_gray8(g.page_w, g.page_h, page)
    factsheet = build_factsheet(text) if with_factsheet else ''
    if with_factsheet and drawn.note:
        factsheet = '\n'.join((s for s in (factsheet, drawn.note) if s))
    return Rendered(png=png_bytes, factsheet=factsheet, width=g.page_w, height=g.page_h, est_image_tokens=_tokens_for(g.page_w, g.page_h) + note_tokens(drawn.note))
