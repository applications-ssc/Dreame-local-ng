"""Gespeicherte Karten des Roboters: eine gemeinsame Antwort auf "welche Karte ist aktiv?"."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import mapblob


@dataclass(frozen=True)
class ActiveMap:
    text: str  # Frame wie vom Roboter (Base64)
    decoded: tuple[bytes, int, int, dict]  # raw, Breite, Hoehe, JSON-Teil
    source: str  # "9" (Kartenliste) oder "9.frame"
    mtime: float

    @property
    def map_id(self) -> int:
        return int.from_bytes(self.decoded[0][0:2], "little")


def _decode(text: Any, source: str, mtime: float) -> ActiveMap | None:
    if not isinstance(text, str) or text.lstrip().startswith("{"):
        return None
    decoded = mapblob.decode_map_text(text)
    if decoded is None or not isinstance(decoded[3], dict):
        return None
    return ActiveMap(text.strip(), decoded, source, mtime)


class MapStore:
    """Liest Slot 9 und ``9.frame``; neu nur, wenn sich eine der Dateien aendert."""

    def __init__(self, root: Callable[[], Path]) -> None:
        self._root = root  # als Funktion: UID/DID stehen erst nach dem Verbinden fest
        self._cache: tuple[Any, tuple[list[dict], int | None], ActiveMap | None] | None = None

    def listing(self) -> tuple[list[dict], int | None]:
        """Eintraege der Kartenliste und ``curr_id`` (siehe ``mapblob.map_list``)."""
        return self._load()[1]

    def current_is_saved(self) -> bool:
        """False, wenn der Roboter auf einer neuen, noch nicht gespeicherten Etage arbeitet."""
        return mapblob.current_is_listed(*self.listing())

    def active(self) -> ActiveMap | None:
        """Aktive gespeicherte Karte.

        Das ist der Eintrag mit ``curr_id``. Fehlt ``curr_id`` oder der Eintrag dazu, gilt der
        erste lesbare Eintrag. Ein neueres ``9.frame`` hat Vorrang, wenn es dieselbe Karte zeigt
        oder die Liste keine aktive Karte nennt.
        """
        return self._load()[2]

    def _load(self):
        root = self._root()
        sig: list[Any] = [str(root)]
        mtimes: dict[str, float] = {}
        for name in ("9", "9.frame"):
            try:
                st = (root / name).stat()
            except OSError:
                sig.append(None)
                continue
            sig.append((st.st_mtime_ns, st.st_size))
            mtimes[name] = st.st_mtime
        cache = self._cache
        if cache is not None and cache[0] == sig:
            return cache
        texts: dict[str, str] = {}
        for name in mtimes:
            try:
                texts[name] = (root / name).read_text(errors="replace")
            except OSError:
                continue
        listing = mapblob.map_list(texts.get("9"))
        cache = self._cache = (sig, listing, self._pick(listing, texts, mtimes))
        return cache

    @staticmethod
    def _pick(listing, texts: dict[str, str], mtimes: dict[str, float]) -> ActiveMap | None:
        entries, curr = listing
        # sort() ist stabil: die aktive Karte zuerst, sonst Reihenfolge der Liste
        listed = None
        for entry in sorted(entries, key=lambda e: e["id"] != curr):
            listed = _decode(entry["blob"], "9", mtimes["9"])
            if listed:
                break
        if listed is None and "9" in texts:  # Slot 9 als einzelner Frame ohne Liste
            listed = _decode(texts["9"], "9", mtimes["9"])
        single = _decode(texts.get("9.frame"), "9.frame", mtimes.get("9.frame", 0.0))
        if single is None or listed is None:
            return listed or single
        same = curr is None or single.map_id == curr
        return single if same and single.mtime > listed.mtime else listed
