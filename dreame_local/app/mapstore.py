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


@dataclass(frozen=True)
class RobotMap:
    """Neuester vollstaendiger Frame, den der Roboter selbst hochgeladen hat (Slot 0/1)."""
    text: str
    map_id: int  # laufende ID aus dem Kopf; nicht die ID der gespeicherten Karte


def shows_map(info: dict[str, Any], active: ActiveMap) -> bool | None:
    """Kann die Integration einen I-Frame des Roboters unveraendert als aktuelle Karte zeigen?

    True: ``ris`` = 2 und die eingebettete Karte (``rism``) ist die aktive gespeicherte Karte.
    False: Der Frame gehoert laut ``curid`` zu einer anderen Karte (neue Etage, Kartierung).
    None: Raeume fehlen im Frame (z. B. L10s), er muss durch die gespeicherte Karte ersetzt werden.
    """
    try:
        if info.get("curid") not in (None, "") and int(info["curid"]) != active.map_id:
            return False
    except (TypeError, ValueError):
        return None
    saved = mapblob.MapFrame.parse(info.get("rism")) if info.get("ris") == 2 else None
    return True if saved is not None and saved.map_id == active.map_id else None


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
        # Signatur, Kartenliste, aktive Karte, Zeit von Slot 9, bereits decodierte Eintraege je ID
        self._cache: tuple[Any, tuple[list[dict], int | None], ActiveMap | None, float, dict[int, ActiveMap | None]] | None = None
        self._robot: tuple[Any, RobotMap | None, bool] | None = None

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

    def current_id(self) -> int | None:
        """Karte, auf der der Roboter arbeitet: ``curr_id``, sonst die aktive Karte.

        Kann eine noch ungespeicherte Karte sein, die :meth:`saved` nicht liefert.
        """
        _, (entries, curr), active, *_ = self._load()
        return curr if active is None or (curr and entries) else active.map_id

    def saved(self, map_id: int) -> ActiveMap | None:
        """Beliebige gespeicherte Karte nach ID; None, wenn sie nicht in der Liste steht."""
        _, (entries, _curr), active, mtime, decoded = self._load()
        if active is not None and active.map_id == map_id:
            return active
        blobs = [e["blob"] for e in entries if e["id"] == map_id]
        if blobs and map_id not in decoded:
            decoded[map_id] = next(filter(None, (_decode(blob, "9", mtime) for blob in blobs)), None)
        return decoded.get(map_id)

    def robot_map(self, active: ActiveMap, live_map_id: int | None) -> RobotMap | None:
        """Frame aus Slot 0/1, den die Integration unveraendert zeigen kann, sonst None.

        ``live_map_id`` ist die Karten-ID des letzten Live-Frames. Der Frame einer anderen als der
        aktiven Karte zaehlt nur, wenn der Roboter gerade auf dieser Karte arbeitet.
        """
        root = self._root()
        newest: tuple[int, Path] | None = None
        for name in ("0", "1"):
            try:
                found = ((root / name).stat().st_mtime_ns, root / name)
            except OSError:
                continue
            newest = found if newest is None else max(newest, found)
        if newest is None:
            return None
        sig = (*newest, active.text, active.mtime)
        cache = self._robot
        if cache is None or cache[0] != sig:
            cache = self._robot = (sig, *self._read_robot(newest[1], newest[0] / 1e9, active))
        _, item, other = cache
        return None if item is None or (other and item.map_id != live_map_id) else item

    @staticmethod
    def _read_robot(path: Path, mtime: float, active: ActiveMap) -> tuple[RobotMap | None, bool]:
        """(Frame, gehoert er zu einer anderen Karte?)"""
        try:
            text = path.read_text(errors="replace").strip()
        except OSError:
            return None, False
        frame = mapblob.MapFrame.parse(text)
        info = frame.info if frame else None
        if frame is None or info is None or frame.kind != "I":
            return None, False
        shown = shows_map(info, active)
        if shown is None:
            return None, False
        if shown and active.mtime > mtime:
            # Die gespeicherte Karte wurde danach geaendert (z. B. Raumname): neuen Stand einbetten.
            # Bei anderer Raumaufteilung passen auch die Pixel des Frames nicht mehr.
            old, new = mapblob.MapFrame.parse(info["rism"]), mapblob.MapFrame(active.decoded[0])
            if old is None or (old.width, old.height, old.pixels) != (new.width, new.height, new.pixels):
                return None, False
            frame.info = {**info, "rism": active.text}
            text = frame.encode()
        return RobotMap(text, frame.map_id), not shown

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
        cache = self._cache = (sig, listing, self._pick(listing, texts, mtimes), mtimes.get("9", 0.0), {})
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
