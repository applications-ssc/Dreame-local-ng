"""Kartenframes des Roboters lesen und schreiben (Base64/zlib, optional in ``mapstr``-Huelle).

Aufbau eines Frames: 27 Bytes Kopf (little endian), Breite x Hoehe Pixel, JSON-Teil.
Einzige Stelle, die dieses Format kennt; alle anderen Module nutzen :class:`MapFrame`,
:func:`decode_map_text` oder :func:`map_list`.
"""
from __future__ import annotations

import base64
import json
import zlib
from typing import Any

# Stufe 4 statt 9: an kuenstlichen Karten rund 20-mal schneller, der Blob waechst um etwa die Haelfte.
PACK_LEVEL = 4
HEADER = 27
_GEOMETRY = (("robot_x", 5), ("robot_y", 7), ("robot_a", 9), ("charger_x", 11), ("charger_y", 13),
             ("charger_a", 15), ("grid", 17), ("left", 23), ("top", 25))


def inflate(text: Any) -> bytes | None:
    """Rohbytes eines Frames; None, wenn der Text kein Frame ist. Ein Schluessel nach "," wird ignoriert."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip().split(",", 1)[0].replace("_", "/").replace("-", "+")
    try:
        return zlib.decompress(base64.b64decode(t + "=" * (-len(t) % 4), validate=False))
    except Exception:
        return None


class MapFrame:
    """Aenderbarer Frame. ``raw`` bleibt byteweise erhalten, soweit nichts gesetzt wird."""

    def __init__(self, raw: bytes) -> None:
        self.raw = bytearray(raw)

    @classmethod
    def parse(cls, text: Any) -> MapFrame | None:
        """Nur der Kopf muss vollstaendig sein; P-Frames ohne lesbaren JSON-Teil sind erlaubt."""
        raw = inflate(text)
        return cls(raw) if raw is not None and len(raw) >= HEADER else None

    def _u16(self, at: int) -> int:
        return int.from_bytes(self.raw[at:at + 2], "little")

    @property
    def map_id(self) -> int:
        return self._u16(0)

    @map_id.setter
    def map_id(self, value: int) -> None:
        self.raw[0:2] = value.to_bytes(2, "little")

    @property
    def kind(self) -> str:
        """"I" (vollstaendig), "P" (Aenderung) oder die Zahl als Text."""
        return chr(self.raw[4]) if 32 <= self.raw[4] < 127 else str(self.raw[4])

    @property
    def frame_id(self) -> int:
        return self._u16(2)

    @property
    def geometry(self) -> dict[str, int]:
        """Position, Ladestation, Raster und Ursprung aus dem Kopf (mm bzw. Grad, vorzeichenbehaftet)."""
        return {name: int.from_bytes(self.raw[at:at + 2], "little", signed=True) for name, at in _GEOMETRY}

    @property
    def robot(self) -> tuple[int, int] | None:
        """Roboterposition (x, y) in mm aus dem Kopf; None, wenn der Roboter keine kennt."""
        x, y, a = (self.geometry[k] for k in ("robot_x", "robot_y", "robot_a"))
        return None if INVALID in (x, y, a) else (x, y)

    @property
    def width(self) -> int:
        return self._u16(19)

    @property
    def height(self) -> int:
        return self._u16(21)

    @property
    def image_end(self) -> int:
        return HEADER + self.width * self.height

    @property
    def pixels(self) -> bytes:
        return bytes(self.raw[HEADER:self.image_end])

    @pixels.setter
    def pixels(self, data: bytes) -> None:
        if len(data) != self.width * self.height:
            raise ValueError("Pixelzahl passt nicht zur Kartengroesse")
        self.raw[HEADER:self.image_end] = data

    @property
    def info(self) -> dict[str, Any] | None:
        """JSON-Teil als neue Kopie; None, wenn er fehlt oder unlesbar ist."""
        try:
            value = json.loads(self.raw[self.image_end:].decode("utf-8"))
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    @info.setter
    def info(self, value: dict[str, Any]) -> None:
        self.raw[self.image_end:] = json.dumps(value, separators=(",", ":")).encode("utf-8")

    def follow(self, live: MapFrame) -> None:
        """Frame-ID und Roboterposition des Live-Frames uebernehmen, damit dessen P-Frames anschliessen."""
        self.raw[2:4] = live.raw[2:4]
        self.raw[5:11] = live.raw[5:11]  # x, y, Winkel als int16

    def encode(self) -> str:
        return base64.b64encode(zlib.compress(bytes(self.raw), PACK_LEVEL)).decode("ascii")


def current_map_id(info: Any) -> int | None:
    """Karten-ID, zu der ein Live-Frame gehoert (``curid`` im JSON-Teil); None, wenn sie fehlt oder unlesbar ist."""
    try:
        return int(info["curid"])
    except (KeyError, TypeError, ValueError):
        return None


def frame_map_id(raw: bytes, info: Any) -> int:
    """``curid``, sonst die ID aus dem Kopf. Bei Live-Frames ist die im Kopf nur eine laufende Nummer."""
    known = current_map_id(info)
    return int.from_bytes(raw[0:2], "little") if known is None else known


def map_list(slot9_text: Any) -> tuple[list[dict], int | None]:
    """Kartenliste (Slot 9): Eintraege mit lesbarem Frame und ``curr_id`` (None = unbekannt).

    Je Eintrag ``id`` (aus dem Frame, nicht das ``id`` des Eintrags), ``name``, ``angle`` (roh), ``blob``.
    """
    try:
        data = json.loads(slot9_text)
    except (TypeError, ValueError):
        return [], None
    if not isinstance(data, dict):
        return [], None
    entries = []
    listed = data.get("mapstr")
    for entry in listed if isinstance(listed, list) else []:
        blob = entry.get("map") if isinstance(entry, dict) else None
        raw = inflate(blob)
        if raw is None or len(raw) < 2:
            continue
        entries.append({"id": int.from_bytes(raw[0:2], "little"), "name": entry.get("name"),
                        "angle": entry.get("angle"), "blob": blob})
    curr = data.get("curr_id")
    try:
        curr = int(curr) if curr else None
    except (TypeError, ValueError):
        curr = None
    return entries, curr


def current_is_listed(entries: list[dict], curr: int | None) -> bool:
    """Siehe ``mapactions.current_is_saved``; ohne Liste oder ``curr_id`` True."""
    ids = {e["id"] for e in entries if e["id"]}
    return not ids or not curr or curr in ids


def decode_map_text(text: str):
    text = text.strip()
    if not text:
        return None
    if text.startswith("{"):
        try:
            entries = json.loads(text).get("mapstr")
        except (ValueError, TypeError):
            return None
        if not isinstance(entries, list):
            return None
        for entry in entries:
            blob = entry.get("map") if isinstance(entry, dict) else None
            # Accept the same map-list wrapper as the cloud API, not
            # recursively nested wrappers or unrelated uploaded JSON.
            if isinstance(blob, str) and not blob.lstrip().startswith("{"):
                decoded = decode_map_text(blob)
                if decoded:
                    return decoded
        return None
    raw = inflate(text)
    if raw is None or len(raw) < HEADER:
        return None
    width = int.from_bytes(raw[19:21], "little")
    height = int.from_bytes(raw[21:23], "little")
    image_end = 27 + width * height
    if width <= 0 or height <= 0 or len(raw) < image_end:
        return None
    try:
        info = json.loads(raw[image_end:].decode("utf-8"))
    except Exception:
        return None
    return raw, width, height, info


INVALID = 32767


def frame_robot(text: str) -> dict | None:
    """Roboterposition aus dem Kopf eines Live-Frames (I- oder P-Frame): {"x", "y", "a"} in mm/Grad.

    Nur die ersten 11 Bytes werden gelesen (Tasshack: robot_position = int16 LE ab Byte 5, 7, 9);
    anders als ``decode_map_text`` wird kein Pixelbereich und kein JSON-Teil verlangt, damit auch
    knappe P-Frames eine Position liefern. 32767 (Winkel, x oder y) und ``"nr"`` im JSON-Teil
    bedeuten "keine Position" (wie bei Tasshack).
    """
    raw = inflate(text)
    if raw is None or len(raw) < 11:
        return None
    x, y, a = (int.from_bytes(raw[i:i + 2], "little", signed=True) for i in (5, 7, 9))
    if INVALID in (x, y, a):
        return None
    if len(raw) >= 27:
        w = int.from_bytes(raw[19:21], "little")
        h = int.from_bytes(raw[21:23], "little")
        tail = raw[27 + w * h:]
        if tail:
            try:
                if json.loads(tail.decode("utf-8")).get("nr"):
                    return None
            except Exception:
                pass
    return {"x": x, "y": y, "a": a}
