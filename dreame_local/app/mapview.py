"""Schnelle Kartenverarbeitung ohne Pixel-Schleifen in Python.

Die Kartenansicht rechnete Raum-Bounding-Boxen, das PNG (4x skaliert) und die
frame_map-Umkodierung pro Pixel in reinem Python – bei grossen Karten mit vielen
Raeumen volle CPU-Last bei jedem Seitenabruf. Hier laufen alle Pixelschritte ueber
bytes.translate / find / Slice-Zuweisung (C-Geschwindigkeit).
"""
from __future__ import annotations

import binascii
import math
import re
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


# Bodenmuster im Kartenbild (analog zur HA-Darstellung): Linien in einer dunkleren Variante der
# Raumfarbe, nur auf den Pixeln der betroffenen Raeume. Masse in Ausgabepixeln (Skalierung 4).
FLOOR_KINDS = ("wood_v", "wood_h", "tile")
_FLOOR_DARK = 0.72


def floor_kinds(attrs: dict) -> dict[int, str]:
    """{Raum-ID: Muster} aus roomattrs-Attributen: Holz vertikal/horizontal, Fliese."""
    out: dict[int, str] = {}
    for rid, a in (attrs or {}).items():
        code = (a or {}).get("floor_code")
        if code == 2:
            out[int(rid)] = "tile"
        elif code == 1:
            out[int(rid)] = "wood_v" if (a or {}).get("direction_code") == 1 else "wood_h"
    return out


def _dark_planes(ids) -> tuple[bytes, bytes, bytes]:
    cols = [tuple(int(c * _FLOOR_DARK) for c in col) if v in ids else col for v, col in enumerate(_COLORS)]
    return tuple(bytes(c[i] for c in cols) for i in range(3))


def render_png(img: bytes, width: int, height: int, scale: int = 4, level: int = 6, hidden=(), floors=None) -> bytes:
    """Kartenbild als RGB-PNG (von oben nach unten, Rohbild ist gespiegelt).

    ``hidden``: Raum-IDs, die wie unbekannt gezeichnet werden (siehe ``hide_rooms``).
    ``floors``: {Raum-ID: "wood_v" | "wood_h" | "tile"}; zeichnet ein Bodenmuster auf die Raumpixel.
    """
    hid = {int(i) for i in hidden or () if isinstance(i, int)}
    img = hide_rooms(img, hidden)
    floors = {int(k): v for k, v in (floors or {}).items() if v in FLOOR_KINDS and 0 < int(k) < 64 and int(k) not in hid}
    W, H = width * scale, height * scale

    def expand(r: bytes, g: bytes, b: bytes) -> bytearray:
        px = bytearray(W * 3)
        for k in range(scale):
            px[k * 3 + 0::scale * 3] = r
            px[k * 3 + 1::scale * 3] = g
            px[k * 3 + 2::scale * 3] = b
        return px

    out = []
    if not floors:
        for y in range(height):
            src = img[(height - 1 - y) * width:(height - y) * width]
            out.append((b"\x00" + bytes(expand(*(src.translate(p) for p in _PLANES)))) * scale)
    else:
        by_kind = {k: {rid for rid, v in floors.items() if v == k} for k in FLOOR_KINDS}
        by_kind = {k: v for k, v in by_kind.items() if v}
        plane_cache: dict[frozenset, tuple] = {}

        def planes(kinds) -> tuple:
            key = frozenset(kinds)
            if key not in plane_cache:
                plane_cache[key] = _dark_planes(set().union(*(by_kind[k] for k in key)))
            return plane_cache[key]

        def row_line(kind: str, yo: int) -> bool:
            return (kind == "tile" and yo % 40 < 3) or (kind == "wood_h" and yo % 20 < 2)

        def patch_cols(row: bytearray, dpx: bytearray, period: int, thick: int, offset: int) -> None:
            for dx in range(thick):
                for ch in range(3):
                    start = ch + 3 * ((offset + dx) % period)
                    row[start::3 * period] = dpx[start::3 * period]

        for y in range(height):
            src = img[(height - 1 - y) * width:(height - y) * width]
            base = expand(*(src.translate(p) for p in _PLANES))
            dark = {k: expand(*(src.translate(p) for p in planes([k]))) for k in by_kind}
            for k in range(scale):
                yo = y * scale + k
                active = [kd for kd in by_kind if row_line(kd, yo)]
                if active:
                    row = expand(*(src.translate(p) for p in planes(active)))
                else:
                    row = bytearray(base)
                if "tile" in by_kind and "tile" not in active:
                    patch_cols(row, dark["tile"], 40, 3, 0)
                if "wood_v" in by_kind:
                    patch_cols(row, dark["wood_v"], 20, 2, 0)
                if "wood_h" in by_kind and "wood_h" not in active:
                    patch_cols(row, dark["wood_h"], 80, 2, ((yo // 20) * 28) % 80)
                out.append(b"\x00" + bytes(row))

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
        if 1 <= v <= 60:  # 61 bis 63 sind in der frame_map-Kodierung belegt (unbekannt, Boden, Wand)
            table[v] = v << 2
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


def _from_frame_map_table() -> bytes:
    """Umkehrung von :data:`FRAME_MAP_TABLE` fuer Live-Frames mit ``fsm`` = 1.

    frame_map-Kodierung: Raum = id << 2 (Bits 0 und 1 sind Zusatzmarken), 248 Boden,
    244 unbekannt, 252 Wand. Ergebnis im Format der gespeicherten Karte
    (Raum = id, 255 Wand, 249 Boden, 252 unbekannt), das :func:`render_png` kennt.
    """
    table = bytearray(256)
    for v in range(256):
        if v == 0:
            table[v] = 0
        elif v == 244:
            table[v] = 252
        elif v in (248, 249, 250, 251):
            table[v] = 249
        elif v in (252, 253, 254, 255):
            table[v] = 255
        else:
            table[v] = v >> 2
    return bytes(table)


FROM_FRAME_MAP_TABLE = _from_frame_map_table()


def from_frame_map(pixels: bytes) -> bytes:
    """Pixel eines Live-Frames (``fsm`` = 1, Raum = id << 2) in die Kodierung der gespeicherten Karte umsetzen."""
    return pixels.translate(FROM_FRAME_MAP_TABLE)


# Hindernistypen laut Tasshack types.py (ObstacleType)
# Namen/Codes: MOVA-Home-Plugin fuer mova.vacuum.r9540h (Modul ObstacleUtil, ObstacleType und
# getObstacleNameByType) fuer 128, 129, 133, 137-139, 142, 158, 163, 169, 201-206, 209, 210,
# 214-217, 228. 130-132, 134 und 136 stammen aus Tasshack (im Plugin ohne eigenen Namen).
# 160 und 235 kommen in keiner Quelle vor und bleiben "unknown". 201 deckt sich mit der
# HA-Anzeige "Festhaltende Moebel" (x=500, y=-3840, 88 %, Origin (-2550, -8400), Raster 50).
OBSTACLE_TYPES = {
    128: "base", 129: "scale", 130: "power_strip", 131: "wire", 132: "toy",
    133: "shoes", 134: "sock", 135: "permanent_stain", 136: "trash_can", 137: "fabric",
    138: "thread", 139: "stain", 142: "obstacle", 158: "pet", 163: "cleaning_tool",
    169: "fluid_stain", 201: "fixed_furniture", 202: "permanent_stain", 205: "large_particle",
    206: "dried_stain", 209: "pet_supplies", 210: "pet_supplies", 214: "stain",
    215: "permanent_stain", 216: "dried_stain", 217: "large_particle", 228: "pen",
}


def _pt(x, y, origin, grid, height):
    return (x - origin[0]) / grid, height - 1 - (y - origin[1]) / grid


def _furniture_center(x, y, w, h, angle):
    """Mittelpunkt der gedrehten Moebel-Grundflaeche in Kartenkoordinaten (mm, y nach oben).

    Gespeichert ist (x, y) fuer die ungedrehte Flaeche w x h (Mitte). Die Flaeche wird um
    90 - Winkel (gegen den Uhrzeigersinn) um ihre obere linke Ecke gedreht; bei 90 Grad bleibt
    alles unveraendert. Angepasst an eine echte Karte (Winkel 0: Mitte liegt ca. (w+h)/2 hoeher als
    gespeichert; Winkel 90: Position stimmt); alles andere ist Annahme.
    """
    t = math.radians(90.0 - angle)
    c, s = math.cos(t), math.sin(t)
    vx, vy = w / 2.0, -h / 2.0
    return (x - w / 2.0 + vx * c - vy * s, y + h / 2.0 + vx * s + vy * c)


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
            fx, fy = _furniture_center(float(f[6]), float(f[7]), float(f[3]), float(f[4]), float(f[9]))
            px, py = _pt(fx, fy, origin, grid, height)
            out["furniture"].append({
                "px": px, "py": py, "w": float(f[3]) / grid, "h": float(f[4]) / grid,
                "a": float(f[9]), "type": int(f[2]),
                "rw": float(f[3]), "rh": float(f[4]),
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


def robot_marker(robot: dict | None, origin, grid: int, height: int) -> dict | None:
    """Roboterposition (mm) -> Bildpixel (y von oben); None bei fehlender Position."""
    if not robot:
        return None
    grid = grid or 50
    px, py = _pt(float(robot["x"]), float(robot["y"]), origin, grid, height)
    return {"x": robot["x"], "y": robot["y"], "a": robot["a"], "px": px, "py": py}


# T ist unsere Ergaenzung: Fahrt ohne Reinigung aus den Positionsmeldungen (``Device.add_map_path``)
MOVE = "T"
STROKE_KINDS = {"S": "sweep", "M": "mop", "W": "both", MOVE: "move"}
_PATH_TOKEN = re.compile(r"([MWSTLl])(-?\d+),(-?\d+)")
PATH_LIMIT = 30000  # Zeichen
PATH_KEEP = 24000  # nach dem Kuerzen; der Abstand vermeidet Kuerzen bei jedem Frame


def trim_path(path: str, limit: int = PATH_LIMIT, keep: int = PATH_KEEP) -> str:
    """Lange Fahrspur vorn kuerzen, ohne den Rest zu verschieben.

    ``L`` ist relativ zum vorigen Punkt. Deshalb beginnt der Rest an einer Tokengrenze und
    bekommt den letzten entfallenen Punkt als absoluten Startpunkt vorangestellt, mit dem
    dort geltenden Typ (S saugen, W saugen und wischen, M wischen; Tasshack ``PathType``).
    """
    if len(path) <= limit:
        return path
    x = y = 0
    kind = "S"
    for token in _PATH_TOKEN.finditer(path):
        op = token[1]
        if token.start() >= len(path) - keep:
            rest = path[token.start():]
            return rest if op in STROKE_KINDS else f"{kind}{x},{y}{rest}"
        tx, ty = int(token[2]), int(token[3])
        x, y = (x + tx, y + ty) if op == "L" else (tx, ty)
        if op in STROKE_KINDS:
            kind = op
    return ""


def path_strokes(raw_path: str) -> list[tuple[str, list[tuple[int, int]]]]:
    """Fahrspur als zusammenhaengende Striche [(M/W/S/T, Punkte)], absolut in mm.

    M/W/S/T beginnen einen Strich, L (relativ) und l (absolut) setzen ihn fort.
    """
    strokes: list[tuple[str, list[tuple[int, int]]]] = []
    x = y = 0
    for op, tx, ty in _PATH_TOKEN.findall(raw_path or ""):
        x, y = (x + int(tx), y + int(ty)) if op == "L" else (int(tx), int(ty))
        if op in STROKE_KINDS or not strokes:
            strokes.append((op if op in STROKE_KINDS else "S", []))
        strokes[-1][1].append((x, y))
    return strokes


def path_coords(raw_path: str) -> list[tuple[int, int]]:
    """Alle vom Roboter gemeldeten Punkte der Fahrspur absolut in mm, ohne Fahrten ohne Reinigung."""
    return [pt for kind, pts in path_strokes(raw_path) if kind != MOVE for pt in pts]


_WALKABLE = bytes(1 if 0 < v < 64 or 100 < v < 200 or v in (249, 250, 251, 254) else 0 for v in range(256))


def path_fit(raw_path: str, pixels: bytes, width: int, height: int, origin, grid: int) -> list[dict]:
    """Diagnose: wie viele Spurpunkte landen je Ausrichtung auf begehbaren Pixeln der Karte?

    ``pixels`` im Format der gespeicherten Karte (Raum 1..63 oder 101..199, 249 Boden), Zeile 0 unten
    wie im Frame. Geprueft werden alle 8 Kombinationen aus x/y-Tausch der Spur und Spiegelung
    gegenueber der angezeigten Karte (``flip_x`` links/rechts, ``flip_y`` oben/unten). Nur zum
    Auswerten, ohne Einfluss auf die Anzeige. Ergebnis nach Trefferquote absteigend.
    """
    pts = path_coords(raw_path)
    if not pts or width <= 0 or height <= 0:
        return []
    grid = grid or 50
    out = []
    for swap in (False, True):
        cells = [(((y if swap else x) - origin[0]) // grid, ((x if swap else y) - origin[1]) // grid) for x, y in pts]
        for flip_x in (False, True):
            for flip_y in (False, True):
                inside = hits = 0
                for col, row in cells:
                    col = width - 1 - col if flip_x else col
                    row = height - 1 - row if flip_y else row
                    if 0 <= col < width and 0 <= row < height:
                        inside += 1
                        hits += _WALKABLE[pixels[row * width + col]]
                out.append({"swap_xy": swap, "flip_x": flip_x, "flip_y": flip_y, "points": len(pts),
                            "inside": inside, "on_floor": hits, "floor_ratio": round(hits / len(pts), 3)})
    return sorted(out, key=lambda e: e["floor_ratio"], reverse=True)


def path_shift(points: list, pixels: bytes, width: int, height: int, reach: int = 24, sample: int = 600) -> list[dict]:
    """Diagnose: welche Verschiebung der gezeichneten Spur trifft die meisten begehbaren Pixel?

    ``points`` aus ``path_points``, ``dx``/``dy`` in Bildpixeln (rechts/unten positiv). Liefert die
    besten fuenf, bei gleicher Quote die kleinste Verschiebung zuerst, danach den Wert ohne Verschiebung.
    """
    if not points or width <= 0 or height <= 0:
        return []
    cells = [(math.floor(x), math.floor(height - 1 - y)) for x, y in points[::-(-len(points) // sample)]]
    out = []
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            hits = sum(_WALKABLE[pixels[(r - dy) * width + c + dx]] for c, r in cells
                       if 0 <= c + dx < width and 0 <= r - dy < height)
            out.append({"dx": dx, "dy": dy, "floor_ratio": round(hits / len(cells), 3)})
    out.sort(key=lambda e: (-e["floor_ratio"], abs(e["dx"]) + abs(e["dy"])))
    return out[:5] + [e for e in out if not e["dx"] and not e["dy"]]


def path_points(raw_path: str, origin, grid: int, height: int, limit: int = 4000, rotated: bool = False) -> list:
    """Pfadtext des Roboters (M/W/S absolut, L relativ) -> Bildpixel-Punkte (y von oben).

    ``rotated``: Live-Frames einer laufenden Kartierung liegen gegenueber den ``tr``-Koordinaten um 90 Grad
    um den Nullpunkt gedreht, Spur (x, y) gehoert zu Karte (-y, x). Gemessen an einer Live-Karte: x/y
    getauscht und links/rechts gespiegelt trifft am besten (``api/pathfit``, 92 %). Dass die Drehung um
    den Nullpunkt geht und nicht um die Bildmitte, ist aus dem dort sichtbaren Versatz abgeleitet.
    """
    grid = grid or 50
    points = path_coords(raw_path)
    if len(points) > limit:
        # gleichmaessig ausduennen statt den Anfang abzuschneiden; der letzte Punkt bleibt erhalten
        step = -(-len(points) // limit)
        last = points[-1]
        points = points[::step]
        if points[-1] != last:
            points.append(last)
    return [list(_pt(-y, x, origin, grid, height) if rotated else _pt(x, y, origin, grid, height)) for x, y in points]


def _thin(points: list, step: int) -> list:
    """Jeder ``step``-te Punkt; der letzte bleibt erhalten."""
    return points if step <= 1 else [*points[:-1:step], points[-1]]


def path_view(raw_path: str, origin, grid: int, height: int, limit: int = 4000, rotated: bool = False) -> list[dict]:
    """Striche fuer die Anzeige: [{"kind": sweep|mop|both|move, "points": Bildpixel}].

    ``rotated`` wie in ``path_points``. Fahrten ohne Reinigung stammen aus dem Kopf der Frames und
    liegen dort schon im Koordinatensystem der Karte.
    """
    grid = grid or 50
    strokes = [(kind, pts) for kind, pts in path_strokes(raw_path) if len(pts) > 1]
    step = -(-sum(len(pts) for _, pts in strokes) // limit)
    return [{"kind": STROKE_KINDS[kind],
             "points": [list(_pt(-y, x, origin, grid, height) if rotated and kind != MOVE
                             else _pt(x, y, origin, grid, height)) for x, y in _thin(pts, step)]}
            for kind, pts in strokes]
