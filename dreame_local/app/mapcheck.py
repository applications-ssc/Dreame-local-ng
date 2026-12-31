"""Diagnose eines hochgeladenen Kartenblobs (``/api/mapcheck``): Format, Kopf und Kennwerte, keine Geometrie der Raeume."""
from __future__ import annotations

import base64
import json
import zlib
from pathlib import Path
from typing import Any

from mapblob import HEADER, MapFrame
from mapview import path_coords
from problem import Problem, describe, failure

# Werte, an denen sich Multi-Map-Zustand erkennen laesst.
MULTI_MAP_KEYS = ("curid", "completeFlag", "ris", "fsm", "multi_map_cnt")


def check(root: Path, name: str, map_path: str = "") -> dict[str, Any]:
    """Prueft ``root/name``, sonst den neuesten Upload. ``map_path`` ist die gesammelte Fahrspur."""
    target = root / name
    if not target.is_file():
        candidates = [p for p in root.rglob("*") if p.is_file() and not p.name.startswith("__")] if root.exists() else []
        if not candidates:
            return failure(Problem("no_uploads", "keine Uploads vorhanden"))
        target = max(candidates, key=lambda p: p.stat().st_mtime)
        name = str(target.relative_to(root))
    result: dict[str, Any] = {"ok": False, "name": name, "size": target.stat().st_size}
    try:
        _check_text(target.read_bytes().decode("utf-8", "replace").strip(), result, map_path)
    except Exception as exc:
        result.update(describe(exc))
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
    bounds = _path_bounds(map_path)
    if bounds:
        result["path_mm"] = bounds
    if text.startswith("{"):
        _check_list(text, result)
    else:
        _check_frame(text, result)


def _check_list(text: str, result: dict[str, Any]) -> None:
    """Kartenliste (Slot 9): prueft jeden ``mapstr``-Eintrag; Kennwerte der aktuellen, sonst der ersten lesbaren Karte.

    Gueltig ist die Liste nur, wenn alle Eintraege lesbar sind.
    """
    result["format"] = "map_list"
    data = json.loads(text)
    listed = data.get("mapstr")
    if not isinstance(listed, list) or not listed:
        raise Problem("map_list_empty", "JSON ohne Karten (mapstr fehlt oder ist leer)")
    curr = data.get("curr_id")
    result["curr_id"] = curr
    frames, maps, errors = [], [], []
    for i, entry in enumerate(listed):
        frame: dict[str, Any] = {"ok": False}
        blob = entry.get("map") if isinstance(entry, dict) else None
        if isinstance(blob, str) and blob.strip():
            _try_frame(blob.strip(), frame)
        else:
            frame.update(describe(Problem("map_entry_empty", "Eintrag ohne Kartendaten")))
        summary = {k: frame[k] for k in ("ok", "map_id", "width", "height", "error") if k in frame}
        if isinstance(entry, dict):
            summary.update({k: entry[k] for k in ("name", "angle") if k in entry})
        maps.append(summary)
        if frame["ok"]:
            frames.append(frame)
        else:
            errors.append(f"Karte {i + 1} von {len(listed)}: {frame.get('error')}")
    current = next((f for f in frames if str(f["map_id"]) == str(curr)), None)
    if frames:
        result.update(current or frames[0])
    result["maps"] = maps
    if curr and (current or not errors):  # ein unlesbarer Eintrag koennte die aktuelle Karte sein
        result["current_listed"] = current is not None
    result["ok"] = not errors
    if errors:
        result.update(describe(Problem("map_entries_unreadable", "; ".join(errors), count=len(errors), total=len(listed))))


def _try_frame(text: str, frame: dict[str, Any]) -> None:
    try:
        _check_frame(text, frame)
    except Exception as exc:
        frame.update(describe(exc))


def _check_frame(text: str, result: dict[str, Any]) -> None:
    """Ein einzelner Frame (Base64/zlib), optional mit Schluessel nach einem Komma."""
    if "," in text:
        text = text.split(",", 1)[0]
        result["embedded_key"] = True
    b64 = text.replace("_", "/").replace("-", "+")
    raw = base64.b64decode(b64 + "=" * (-len(b64) % 4), validate=False)
    result["decoded_len"] = len(raw)
    result["magic"] = raw[:4].hex()
    try:
        plain = zlib.decompress(raw)
        result["zlib"] = True
    except zlib.error:
        result["zlib"] = False
        result["plain_len"] = len(raw)
        raise Problem("map_not_zlib", "kein zlib-Header – Blob ist vermutlich verschlüsselt "
                      f"oder keine Karte (Magic {result['magic']})", magic=result["magic"]) from None
    result["plain_len"] = len(plain)
    if len(plain) < HEADER:
        raise Problem("map_frame_short", f"Frame zu kurz ({len(plain)} statt mindestens {HEADER} Bytes)",
                      length=len(plain), min=HEADER)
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
