"""Diagnose eines hochgeladenen Kartenblobs (``/api/mapcheck``): Format, Kopf und Kennwerte, keine Geometrie der Raeume."""
from __future__ import annotations

import base64
import json
import zlib
from pathlib import Path
from typing import Any

from mapblob import HEADER, MapFrame
from mapview import path_coords

# Werte, an denen sich Multi-Map-Zustand erkennen laesst.
MULTI_MAP_KEYS = ("curid", "completeFlag", "ris", "fsm", "multi_map_cnt")


def check(root: Path, name: str, map_path: str = "") -> dict[str, Any]:
    """Prueft ``root/name``, sonst den neuesten Upload. ``map_path`` ist die gesammelte Fahrspur."""
    target = root / name
    if not target.is_file():
        candidates = [p for p in root.rglob("*") if p.is_file() and not p.name.startswith("__")] if root.exists() else []
        if not candidates:
            return {"ok": False, "error": "keine Uploads vorhanden"}
        target = max(candidates, key=lambda p: p.stat().st_mtime)
        name = str(target.relative_to(root))
    result: dict[str, Any] = {"ok": False, "name": name, "size": target.stat().st_size}
    try:
        _check_text(target.read_bytes().decode("utf-8", "replace").strip(), result, map_path)
    except Exception as exc:
        result["error"] = str(exc)
    return result


def _path_bounds(map_path: str) -> dict[str, Any] | None:
    """Grenzen der Fahrspur in mm, wie der Roboter sie meldet (bei einer Kartierung x/y anders als im Kopf)."""
    pts = path_coords(map_path)
    if not pts:
        return None
    xs, ys = zip(*pts, strict=True)
    return {"n": len(pts), "x": [min(xs), max(xs)], "y": [min(ys), max(ys)],
            "first": list(pts[0]), "last": list(pts[-1])}


def _check_text(text: str, result: dict[str, Any], map_path: str) -> None:
    result["text_len"] = len(text)
    result["head"] = text[:60]
    if "," in text:
        text = text.split(",", 1)[0]
        result["embedded_key"] = True
    b64 = text.replace("_", "/").replace("-", "+")
    raw = base64.b64decode(b64 + "=" * (-len(b64) % 4), validate=False)
    result["decoded_len"] = len(raw)
    bounds = _path_bounds(map_path)
    if bounds:
        result["path_mm"] = bounds
    result["magic"] = raw[:4].hex()
    try:
        plain = zlib.decompress(raw)
        result["zlib"] = True
    except zlib.error:
        result["zlib"] = False
        result["plain_len"] = len(raw)
        result["error"] = ("kein zlib-Header – Blob ist vermutlich verschlüsselt "
                           f"oder keine Karte (Magic {result['magic']})")
        return
    result["plain_len"] = len(plain)
    if len(plain) < HEADER:
        return
    frame = MapFrame(plain)
    result.update(map_id=frame.map_id, frame_id=frame.frame_id, frame_type=frame.raw[4],
                  width=frame.width, height=frame.height, header=frame.geometry, image_size=frame.image_end)
    if len(plain) >= frame.image_end:
        try:
            meta = json.loads(plain[frame.image_end:].decode("utf-8"))
            result["json_keys"] = sorted(meta.keys())
            result["json_timestamp_ms"] = meta.get("timestamp_ms")
            for key in MULTI_MAP_KEYS:
                if key in meta:
                    result[f"json_{key}"] = meta[key]
            # Kleine Skalare (Drehung, Winkel, Flags); Listen, Objekte und die Fahrspur bleiben aussen vor.
            result["json_scalars"] = {
                k: v for k, v in meta.items()
                if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) <= 40 and k != "tr")
            }
        except Exception as exc:
            result["json_error"] = str(exc)
    result["ok"] = True
