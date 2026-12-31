"""Hindernisse (``ai_obstacle``) festhalten, sobald sie in einem Karten-Frame auftauchen.

Beobachtung (Karte 15): Die Liste steht nur zeitweise in den Frames (um eine Reinigung);
in Ruhe-Frames fehlt sie oder ist leer. Deshalb wird die jeweils letzte nicht leere Liste
je Karte in ``obstacles.json`` gespeichert und angezeigt, bis eine neuere kommt.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import mapblob
from fsutil import write_atomic

FILE = "obstacles.json"
# Ohne ``curid`` zaehlt die laufende ID des Frames; ohne Grenze waechst die Datei dann mit jeder Fahrt.
KEEP = 16
_lock = threading.Lock()  # Uploads und Web-UI schreiben aus verschiedenen Threads


def frame_obstacles(text: str) -> tuple[int, list] | None:
    """(Karten-ID, nicht leere ai_obstacle-Liste) aus einem Frame-Text; sonst None."""
    dec = mapblob.decode_map_text(text) if isinstance(text, str) else None
    if not dec or not isinstance(dec[3], dict):
        return None
    lst = dec[3].get("ai_obstacle")
    if not isinstance(lst, list) or not lst:
        return None
    return mapblob.frame_map_id(dec[0], dec[3]), lst


def _read(path: Path) -> dict[str, dict]:
    """``{Karten-ID: {"saved_at", "ai_obstacle"}}``; "" steht fuer eine unbekannte Karte."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    maps = data.get("maps")
    if not isinstance(maps, dict):  # bisheriges Format: nur eine Karte
        maps = {_key(data.get("map_id")): data}
    return {k: {"saved_at": v.get("saved_at") or 0, "ai_obstacle": v["ai_obstacle"]} for k, v in maps.items()
            if isinstance(v, dict) and isinstance(v.get("ai_obstacle"), list) and v["ai_obstacle"]}


def _key(map_id: int | None) -> str:
    return "" if map_id is None else str(map_id)


def save(data_dir: Path, map_id: int | None, lst: list, now: float | None = None) -> bool:
    """Liste dieser Karte speichern; False, wenn sie unveraendert ist."""
    path, key = Path(data_dir) / FILE, _key(map_id)
    with _lock:
        maps = _read(path)
        if key in maps and maps[key]["ai_obstacle"] == lst:
            return False
        maps[key] = {"saved_at": int(now or time.time()), "ai_obstacle": lst}
        newest = sorted(maps, key=lambda k: (k == key, maps[k]["saved_at"]))[-KEEP:]
        write_atomic(path, json.dumps({"maps": {k: maps[k] for k in newest}}))
    return True


def load(data_dir: Path, map_id: int | None = None) -> dict[str, Any] | None:
    """Gespeicherte Liste der Karte; ohne Karten-ID die neueste."""
    maps = _read(Path(data_dir) / FILE)
    if map_id is None:
        return max(maps.values(), key=lambda v: v["saved_at"], default=None)
    return maps.get(_key(map_id)) or maps.get("")


def remember_from_text(data_dir: Path, text: str) -> bool:
    """Frame-Text auswerten und eine nicht leere Hindernisliste speichern."""
    found = frame_obstacles(text)
    return bool(found) and save(data_dir, found[0], found[1])
