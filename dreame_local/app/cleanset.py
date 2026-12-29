"""Bestaetigte Raumwerte der Individuellen Reinigung, die der letzte Karten-Frame noch nicht enthaelt.

``customeClean`` ersetzt am Roboter immer die Werte aller Raeume. Der Roboter laedt den Frame mit
den neuen Werten aber erst spaeter hoch (Slot 0/1). Ohne dieses Gedaechtnis baut die naechste
Aenderung auf dem alten Frame auf und setzt die vorige zurueck.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import mapactions
from fsutil import write_atomic

FILE = "cleanset_edits.json"
# Ein Frame kann kurz vor der Aenderung entstanden sein und danach ankommen. Erst wenn er deutlich
# juenger ist, gilt er als massgeblich, auch wenn er andere Werte zeigt (Aenderung in der App).
GRACE = 30.0


class CleansetEdits:
    """``{Karte: {Raum: {Feld: [Wert, Zeitpunkt]}}}``; ueberlebt einen Neustart."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / FILE
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            data = {}
        self._edits: dict[str, dict[str, dict[str, list]]] = data if isinstance(data, dict) else {}

    def remember(self, key: str, rooms: dict[Any, dict], now: float | None = None) -> None:
        now = time.time() if now is None else now
        edits = self._edits.setdefault(key, {})
        for rid, fields in rooms.items():
            for name, value in fields.items():
                if value is not None:
                    edits.setdefault(str(rid), {})[name] = [value, now]
        self._save()

    def merge(self, frame_cleanset: Any, key: str, frame_time: float) -> Any:
        """Frame-Werte mit den noch offenen Aenderungen; erledigte werden vergessen."""
        edits = self._edits.get(key)
        if not edits:
            return frame_cleanset
        seen = mapactions.cleanset_values(frame_cleanset)
        if not seen:
            return frame_cleanset
        left = {}
        for rid, fields in edits.items():
            shown = seen.get(int(rid))
            if shown is None:
                continue
            keep = {n: e for n, e in fields.items()
                    if frame_time < e[1] or (shown.get(n) != e[0] and frame_time <= e[1] + GRACE)}
            if keep:
                left[rid] = keep
        if left != edits:
            if left:
                self._edits[key] = left
            else:
                self._edits.pop(key)
            self._save()
        if not left:
            return frame_cleanset
        return mapactions.apply_cleanset(frame_cleanset, {r: {n: e[0] for n, e in f.items()} for r, f in left.items()})

    def _save(self) -> None:
        try:
            write_atomic(self.path, json.dumps(self._edits))
        except OSError:
            pass  # gilt dann nur bis zum Neustart
