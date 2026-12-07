"""Schnelle Kartenverarbeitung ohne Pixel-Schleifen in Python.

Die Kartenansicht rechnete Raum-Bounding-Boxen, das PNG (4x skaliert) und die
frame_map-Umkodierung pro Pixel in reinem Python – bei grossen Karten mit vielen
Raeumen volle CPU-Last bei jedem Seitenabruf. Hier laufen alle Pixelschritte ueber
bytes.translate / find / Slice-Zuweisung (C-Geschwindigkeit).
"""
from __future__ import annotations

import binascii
import struct
import zlib

ROOM_PALETTE = ["#4c78a8", "#f58518", "#54a24b", "#b279a2", "#72b7b2", "#e45756", "#9d755d", "#bab0ac"]
_BASE_COLORS = {
    0: (250, 250, 250), 255: (45, 45, 45), 254: (43, 108, 176),
    253: (160, 174, 192), 252: (160, 160, 160), 251: (210, 80, 80),
    250: (235, 180, 100), 249: (72, 187, 120), 248: (160, 220, 160),
}


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _color_table() -> list[tuple[int, int, int]]:
    room = [_rgb(c) for c in ROOM_PALETTE]
    table = []
    for v in range(256):
        if 0 < v < 64:
            table.append(room[(v - 1) % len(room)])
        elif 100 < v < 200:
            table.append(room[(v - 101) % len(room)])
        else:
            table.append(_BASE_COLORS.get(v, (120, 120, 120)))
    return table


_COLORS = _color_table()
_PLANES = [bytes(c[i] for c in _COLORS) for i in range(3)]


def room_bboxes(img: bytes, width: int, height: int) -> dict[int, list[int]]:
    """Raum-ID (1..63) -> [x0, y0, x1, y1] im Rohbild (y von unten)."""
    boxes: dict[int, list[int]] = {}
    for y in range(height):
        row = img[y * width:(y + 1) * width]
        for v in set(row):
            if not 0 < v < 64:
                continue
            first = row.find(v)
            last = row.rfind(v)
            b = boxes.get(v)
            if b is None:
                boxes[v] = [first, y, last, y]
            else:
                if first < b[0]: b[0] = first
                if last > b[2]: b[2] = last
                b[3] = y
    return boxes


def render_png(img: bytes, width: int, height: int, scale: int = 4, level: int = 6) -> bytes:
    """Kartenbild als RGB-PNG (von oben nach unten, Rohbild ist gespiegelt)."""
    W, H = width * scale, height * scale
    out = []
    for y in range(height):
        src = img[(height - 1 - y) * width:(height - y) * width]
        r, g, b = (src.translate(p) for p in _PLANES)
        px = bytearray(W * 3)
        for k in range(scale):
            px[k * 3 + 0::scale * 3] = r
            px[k * 3 + 1::scale * 3] = g
            px[k * 3 + 2::scale * 3] = b
        out.append((b"\x00" + bytes(px)) * scale)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", binascii.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack("!IIBBBBB", W, H, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(out), level))
        + chunk(b"IEND", b"")
    )


def _frame_map_table() -> bytes:
    table = bytearray(256)
    for v in range(256):
        if 1 <= v <= 6:
            table[v] = (v << 2) & 0xFF
        elif v == 0:
            table[v] = 0
        elif v in (249, 250, 251, 254):
            table[v] = 248
        elif v == 252:
            table[v] = 244
        else:
            table[v] = 252
    return bytes(table)


FRAME_MAP_TABLE = _frame_map_table()


def to_frame_map(pixels: bytes) -> bytes:
    """Rohpixel auf frame_map-Kodierung umstellen (Raum = id << 2, Wand 252, ...)."""
    return pixels.translate(FRAME_MAP_TABLE)
