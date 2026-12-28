"""Raum-Attribute aus den Kartendaten des Roboters (nur lesen).

Quellen (an den Archivdaten des MOVA Z60 Ultra Roller belegt):
* Kartenliste (Slot 9): ``seg_inf[<Raum>]`` mit ``name`` (Base64, UTF-8), ``material``,
  ``direction``, ``type``, ``index`` und ``cleanareaorder`` (Liste aus ``{Raum: Position}``).
* Frame aus Slot 0/1 (Reinigungsprotokoll): ``cleanset[<Raum>]`` mit 7 Werten.

Belegt (MOVAhome-Plugin r9540h, index.android.bundle: ``setCleanSet``, ``commitCleanSet``,
``renderCleanSet``, ``decodeRecommandMopEffect``; Reihenfolge zusaetzlich durch die
HA-Integration):

* 0 Saugstufe, 1 Wasserstufe, 2 Wiederholungen, 3 Reihenfolge
* 4 ``cleanType`` = Modus je Raum: 0 nur Saugen, 1 nur Wischen, 2 Wischen und Saugen
* 5 ``mopEffect`` = Bitfeld: Bits 0-3 Wischroute, 4-7 Wasserstufe, 8-11 Wischeffekt-Zustand
  (die Bedeutung der einzelnen Zahlenwerte steht im Plugin nicht)
* 6 ``mopTemperature``; wird nur vom Plugin gesendet, wenn ``supportMopTemperature`` gilt
  (in der Plugin-Konfiguration von mova.vacuum.r9540h ist das ``false``).

Die Positionen 0 bis 2 sind nach dem Plugin sicher, bleiben aber wie bisher als nicht
bestaetigt markiert, solange sie nicht an Roboterdaten gegengeprueft sind.
"""
from __future__ import annotations

import base64
import json
from typing import Any

MATERIAL = {0: "Kein Material", 1: "Holz", 2: "Fliese", 5: "Mittel- bis Hochflorteppich", 6: "Kurzflorteppich", 7: "Teppich"}
DIRECTION = {0: "horizontal", 1: "vertikal"}
# Raumtyp-Codes nach Tasshack/dreame-vacuum (dreame/types.py, SEGMENT_TYPE_CODE_TO_NAME).
# Quelle fremd und fuer den MOVA nicht geprueft: in der Oberflaeche als nicht belegt markiert.
SEGMENT_TYPES = {
    0: "Raum", 1: "Wohnzimmer", 2: "Hauptschlafzimmer", 3: "Arbeitszimmer", 4: "Küche",
    5: "Esszimmer", 6: "Badezimmer / WC", 7: "Balkon", 8: "Flur", 9: "Hauswirtschaftsraum",
    10: "Abstellraum", 11: "Besprechungsraum", 12: "Büro", 13: "Fitnessbereich",
    14: "Freizeitbereich", 15: "Nebenschlafzimmer",
}

# Position in cleanset -> (Schluessel, Anzeigename, belegt?)
CLEANSET_FIELDS = (
    ("suction", "Saugstufe", False),
    ("water", "Wischfeuchtigkeit", False),
    ("times", "Wiederholungen", False),
    ("order", "Reihenfolge", True),
    ("mode", "", True),
    ("f", "Wischeffekt", False),
    ("g", "Wischtemperatur", False),
)

MODE = {0: "Saugen", 1: "Wischen", 2: "Wischen und Saugen"}


def decode_mop_effect(value: Any) -> dict[str, int] | None:
    """Bitfeld aus Position 5 (wie ``decodeRecommandMopEffect`` im Plugin)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return {"route": value & 15, "water": (value >> 4) & 15, "effect": (value >> 8) & 15}


def effective_wetness(values: list) -> int | None:
    """Feuchtigkeit 1..32 eines Raums aus dem Frame-``cleanset`` (Tasshack ``set_segment_cleanset``).

    Mit gesetzter Wischeinstellung (Position 5) steht die Stufe in deren Halbbytes: Wasser 1/2/3 ergibt
    5/16/27; sind beide Halbbytes 0, gilt Position 1 direkt. Ohne Wischeinstellung gilt Position 1.
    """
    try:
        raw = int(values[1])
    except (IndexError, TypeError, ValueError):
        return None
    ms = values[5] if len(values) > 5 and isinstance(values[5], (int, float)) else 0
    ms = int(ms)
    if ms <= 0:
        return raw if 1 <= raw <= 32 else None
    v1, v2 = (ms >> 4) & 15, (ms >> 8) & 15
    if v1 == 0 and v2 == 0:
        return raw if 1 <= raw <= 32 else 16
    water = v1 if v2 == 0 else (v2 if v2 <= 3 else (raw - 1 if 1 < raw < 5 else 1))
    return 5 if water == 1 else 27 if water == 3 else 16


def _setting(key: str, label: str, value: Any, sure: bool) -> dict:
    out = {"key": key, "label": label, "value": value, "sure": sure}
    if key == "mode":
        out["value"] = MODE.get(value, f"Code {value}")
        out["raw"] = value
    elif key == "f":
        parts = decode_mop_effect(value)
        if parts:
            out["raw"] = value
            out["parts"] = parts
            out["value"] = f"Route {parts['route']} · Wasser {parts['water']} · Effekt {parts['effect']}"
    return out


def _name(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return ""
    try:
        return base64.b64decode(value, validate=True).decode("utf-8")
    except Exception:
        return value


def parse_cleanset(value: Any) -> dict[int, list]:
    """cleanset aus dem Frame (dict oder JSON-Text) als {Raum: Werteliste}."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    out: dict[int, list] = {}
    if isinstance(value, dict):
        for k, v in value.items():
            if str(k).isdigit() and isinstance(v, list):
                out[int(k)] = v
    return out


def room_attributes(map_info: dict, cleanset: Any = None, mop_temperature: bool = False) -> dict[int, dict]:
    """{Raum-ID: Attribute} aus ``seg_inf``, ``cleanareaorder`` und optional ``cleanset``.

    ``mop_temperature``: Modell unterstuetzt die Wischtemperatur (Plugin ``supportMopTemperature``);
    sonst wird Position 6 nicht ausgegeben.
    """
    result: dict[int, dict] = {}
    seg = map_info.get("seg_inf") if isinstance(map_info, dict) else None
    for key, entry in (seg.items() if isinstance(seg, dict) else []):
        if not str(key).isdigit() or not isinstance(entry, dict):
            continue
        mat, direction = entry.get("material"), entry.get("direction")
        result[int(key)] = {
            "name": _name(entry.get("name")),
            "type": entry.get("type"),
            "type_name": SEGMENT_TYPES.get(entry.get("type")) if isinstance(entry.get("type"), int) else None,
            "index": entry.get("index"),
            "floor": MATERIAL.get(mat, f"Code {mat}") if mat is not None else None,
            "floor_code": mat,
            "direction": DIRECTION.get(direction, f"Code {direction}") if direction is not None else None,
            "direction_code": direction,
        }
    for item in map_info.get("cleanareaorder") or []:
        if isinstance(item, dict):
            for k, pos in item.items():
                if str(k).isdigit():
                    result.setdefault(int(k), {})["order_map"] = pos
    for rid, values in parse_cleanset(cleanset).items():
        attrs = result.setdefault(rid, {})
        attrs["cleanset"] = values
        if len(values) > 5 and isinstance(values[5], (int, float)) and 1 <= int(values[5]) & 15 <= 3:
            attrs["route"] = int(values[5]) & 15
        wet = effective_wetness(values)
        if wet is not None:
            attrs["wetness"] = wet
        attrs["settings"] = [
            _setting(key, label, values[i], sure)
            for i, (key, label, sure) in enumerate(CLEANSET_FIELDS)
            if i < len(values) and (key != "g" or mop_temperature)
        ]
    return result
