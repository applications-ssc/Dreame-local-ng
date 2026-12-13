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


def hide_rooms(img: bytes, hidden) -> bytes:
    """Pixel ausgeblendeter Raeume (IDs 1..63) wie unbekannt (0) zeichnen.

    Annahme: Wert 0 bedeutet ausserhalb/unbekannt. Das Rohbild selbst bleibt unveraendert.
    """
    ids = {int(i) for i in hidden or () if isinstance(i, int) and 0 < i < 64}
    if not ids:
        return img
    table = bytearray(range(256))
    for i in ids:
        table[i] = 0
    return img.translate(bytes(table))


def render_png(img: bytes, width: int, height: int, scale: int = 4, level: int = 6, hidden=()) -> bytes:
    """Kartenbild als RGB-PNG (von oben nach unten, Rohbild ist gespiegelt).

    ``hidden``: Raum-IDs, die wie unbekannt gezeichnet werden (siehe ``hide_rooms``).
    """
    img = hide_rooms(img, hidden)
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


# Hindernistypen laut Tasshack types.py (ObstacleType)
OBSTACLE_TYPES = {
    128: "base", 129: "scale", 130: "power_strip", 131: "wire", 132: "toy",
    133: "shoes", 134: "sock", 135: "poo", 136: "trash_can", 137: "fabric",
    138: "thread", 139: "stain",
}


def _pt(x, y, origin, grid, height):
    return (x - origin[0]) / grid, height - 1 - (y - origin[1]) / grid


def map_markers(raw: bytes, info: dict, origin, grid: int, height: int) -> dict:
    """Marker einer Karte in Bildpixeln (y von oben), wie sie Tasshack liest.

    Ladestation: Header-Bytes 11..16 (x, y, Winkel als int16 LE; 32767 = ungueltig),
    "nc" im JSON schaltet sie ab. Hindernisse: info["ai_obstacle"] = [x, y, Typ,
    Wahrscheinlichkeit, ...]. Punkte: info["sp"] = [[x, y], ...].
    """
    grid = grid or 50
    out: dict = {"charger": None, "obstacles": [], "points": [], "carpets": [], "furniture": []}
    ch = info.get("charger")
    if isinstance(ch, (list, tuple)) and len(ch) >= 2 and not info.get("nc"):
        try:
            px, py = _pt(float(ch[0]), float(ch[1]), origin, grid, height)
            out["charger"] = {"px": px, "py": py, "a": 0}
        except (TypeError, ValueError):
            pass
    if out["charger"] is None and len(raw) >= 17 and not info.get("nc"):
        x, y, a = (int.from_bytes(raw[i:i + 2], "little", signed=True) for i in (11, 13, 15))
        if x != 32767 and y != 32767 and a != 32767:
            px, py = _pt(x, y, origin, grid, height)
            out["charger"] = {"px": px, "py": py, "a": a}
    for o in info.get("ai_obstacle") or []:
        try:
            px, py = _pt(float(o[0]), float(o[1]), origin, grid, height)
            t = int(o[2])
            poss = float(o[3]) if len(o) > 3 else 0.0
        except (TypeError, ValueError, IndexError):
            continue
        out["obstacles"].append({
            "px": px, "py": py, "type": OBSTACLE_TYPES.get(t, "unknown"),
            "code": t, "possibility": int(poss * 100),
            # Felder ab Index 4 roh durchreichen (Bedeutung unbelegt; Tasshack liest sie nur
            # bei o[4] >= 1000), damit sie sich mit den HA-Attributen vergleichen lassen.
            "extra": [v for v in o[4:] if isinstance(v, (int, float, str)) or v is None],
        })
    # Teppiche: carpet_polygon = {id: [[x1, y1, x2, y2, ...], 7, 0]} (flache Punktliste
    # in Kartenkoordinaten; Bedeutung der letzten zwei Werte unbekannt).
    cp = info.get("carpet_polygon")
    for cid, entry in (cp.items() if isinstance(cp, dict) else []):
        try:
            flat = entry[0]
            pts = [list(_pt(float(flat[i]), float(flat[i + 1]), origin, grid, height))
                   for i in range(0, len(flat) - 1, 2)]
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if len(pts) >= 3:
            out["carpets"].append({"id": str(cid), "pts": pts})
    # Moebel: funiture_info (sic) = [[0, ?, typ, breite, tiefe, 0, x, y, 0, winkel, ...], ...];
    # Platzhalter mit Typ -1 werden uebersprungen. Feldbedeutung nur aus Daten abgeleitet.
    for f in info.get("funiture_info") or []:
        try:
            if len(f) < 10 or int(f[2]) < 0:
                continue
            px, py = _pt(float(f[6]), float(f[7]), origin, grid, height)
            out["furniture"].append({
                "px": px, "py": py, "w": float(f[3]) / grid, "h": float(f[4]) / grid,
                "a": float(f[9]), "type": int(f[2]),
            })
        except (TypeError, ValueError, IndexError):
            continue
    # pointinfo.tpoint = [[x, y, 0, 0]] (Zielpunkte)
    for e in info.get("pointinfo") or []:
        for q in (e.get("tpoint") if isinstance(e, dict) else None) or []:
            try:
                px, py = _pt(float(q[0]), float(q[1]), origin, grid, height)
                out["points"].append({"px": px, "py": py})
            except (TypeError, ValueError, IndexError):
                continue
    for q in info.get("sp") or []:
        try:
            px, py = _pt(float(q[0]), float(q[1]), origin, grid, height)
        except (TypeError, ValueError, IndexError):
            continue
        out["points"].append({"px": px, "py": py})
    return out
