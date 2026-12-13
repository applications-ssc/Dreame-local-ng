"""Hindernisse (``ai_obstacle``) festhalten, sobald sie in einem Karten-Frame auftauchen.

Beobachtung (Karte 15): Die Liste steht nur zeitweise in den Frames (um eine Reinigung);
in Ruhe-Frames fehlt sie oder ist leer. Deshalb wird die jeweils letzte nicht leere Liste
samt Karten-ID in ``obstacles.json`` gespeichert und angezeigt, bis eine neuere kommt.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import mapblob

FILE = "obstacles.json"


def frame_obstacles(text: str) -> tuple[int | None, list] | None:
    """(Karten-ID, nicht leere ai_obstacle-Liste) aus einem Frame-Text; sonst None."""
    dec = mapblob.decode_map_text(text) if isinstance(text, str) else None
    if not dec:
        return None
    lst = dec[3].get("ai_obstacle")
    if not isinstance(lst, list) or not lst:
        return None
    return int.from_bytes(dec[0][0:2], "little"), lst


def save(data_dir: Path, map_id: int | None, lst: list, now: float | None = None) -> bool:
    """Liste speichern; False, wenn sie unveraendert ist."""
    path = Path(data_dir) / FILE
    try:
        old = json.loads(path.read_text())
        if old.get("map_id") == map_id and old.get("ai_obstacle") == lst:
            return False
    except (OSError, ValueError):
        pass
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"map_id": map_id, "saved_at": int(now or time.time()), "ai_obstacle": lst}))
    os.replace(tmp, path)
    return True


def load(data_dir: Path, map_id: int | None = None) -> dict[str, Any] | None:
    """Gespeicherte Liste; bei bekannter Karten-ID nur, wenn sie passt."""
    try:
        data = json.loads((Path(data_dir) / FILE).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("ai_obstacle"), list) or not data["ai_obstacle"]:
        return None
    if map_id is not None and data.get("map_id") not in (None, map_id):
        return None
    return data


def remember_from_text(data_dir: Path, text: str) -> bool:
    """Frame-Text auswerten und eine nicht leere Hindernisliste speichern."""
    found = frame_obstacles(text)
    return bool(found) and save(data_dir, found[0], found[1])
