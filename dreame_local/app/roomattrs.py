"""Raum-Attribute aus den Kartendaten des Roboters (nur lesen).

Quellen (an den Archivdaten des MOVA Z60 Ultra Roller belegt):
* Kartenliste (Slot 9): ``seg_inf[<Raum>]`` mit ``name`` (Base64, UTF-8), ``material``,
  ``direction``, ``type``, ``index`` und ``cleanareaorder`` (Liste aus ``{Raum: Position}``).
* Frame aus Slot 0/1 (Reinigungsprotokoll): ``cleanset[<Raum>]`` mit 7 Werten.

Nur die Reihenfolge (Position 4) ist belegt (stimmt mit ``order`` der HA-Integration
ueberein). Alle anderen Positionen sind Annahmen und im Ergebnis als ``vermutet``
gekennzeichnet; ``f`` und ``g`` sind unbekannt.
"""
from __future__ import annotations

import base64
import json
from typing import Any

MATERIAL = {1: "Holz", 2: "Fliese"}
DIRECTION = {0: "horizontal", 1: "vertikal"}

# Position in cleanset -> (Schluessel, Anzeigename, belegt?)
CLEANSET_FIELDS = (
    ("suction", "Saugstufe", False),
    ("water", "Wasser", False),
    ("times", "Wiederholungen", False),
    ("order", "Reihenfolge", True),
    ("mode", "Modus", False),
    ("f", "Wert f", False),
    ("g", "Wert g", False),
)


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


def room_attributes(map_info: dict, cleanset: Any = None) -> dict[int, dict]:
    """{Raum-ID: Attribute} aus ``seg_inf``, ``cleanareaorder`` und optional ``cleanset``."""
    result: dict[int, dict] = {}
    seg = map_info.get("seg_inf") if isinstance(map_info, dict) else None
    for key, entry in (seg.items() if isinstance(seg, dict) else []):
        if not str(key).isdigit() or not isinstance(entry, dict):
            continue
        mat, direction = entry.get("material"), entry.get("direction")
        result[int(key)] = {
            "name": _name(entry.get("name")),
            "type": entry.get("type"),
            "floor": MATERIAL.get(mat, f"Code {mat}") if mat is not None else None,
            "floor_code": mat,
            "direction": DIRECTION.get(direction, f"Code {direction}") if direction is not None else None,
        }
    for item in map_info.get("cleanareaorder") or []:
        if isinstance(item, dict):
            for k, pos in item.items():
                if str(k).isdigit():
                    result.setdefault(int(k), {})["order_map"] = pos
    for rid, values in parse_cleanset(cleanset).items():
        attrs = result.setdefault(rid, {})
        attrs["cleanset"] = values
        attrs["settings"] = [
            {"key": key, "label": label, "value": values[i], "sure": sure}
            for i, (key, label, sure) in enumerate(CLEANSET_FIELDS) if i < len(values)
        ]
    return result
