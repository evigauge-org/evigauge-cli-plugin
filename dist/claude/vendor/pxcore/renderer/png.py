from __future__ import annotations
import struct
import zlib
from typing import List
_SIG = b'\x89PNG\r\n\x1a\n'

def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 4294967295)

def encode_gray8(width: int, height: int, rows: List[bytearray]) -> bytes:
    if len(rows) != height:
        raise ValueError(f'expected {height} rows, got {len(rows)}')
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 0, 0, 0, 0)
    raw = bytearray()
    for r in rows:
        if len(r) != width:
            raise ValueError('row width mismatch')
        raw.append(0)
        raw.extend(r)
    idat = zlib.compress(bytes(raw), 6)
    return _SIG + _chunk(b'IHDR', ihdr) + _chunk(b'IDAT', idat) + _chunk(b'IEND', b'')

def decode_gray8_dims(png: bytes) -> tuple:
    if png[:8] != _SIG:
        raise ValueError('not a PNG')
    length, = struct.unpack('>I', png[8:12])
    tag = png[12:16]
    if tag != b'IHDR':
        raise ValueError('first chunk is not IHDR')
    w, h = struct.unpack('>II', png[16:24])
    return (w, h)
