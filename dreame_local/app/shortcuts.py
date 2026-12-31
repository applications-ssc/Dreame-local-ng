"""Kurzbefehle (Shortcuts) des Roboters: benannte Raumlisten mit Einstellungen.

Reine Funktionen ohne aiohttp, damit sie ohne Roboter testbar sind.

Quellen (gelesen, **nicht am Roboter geprueft**):
* Geraete-Plugin des MOVA Z60 Ultra Roller (``index.android.bundle``,
  versionCode 1242): Klasse ``VacuumExtend`` (``getQuickCommandList``,
  ``getQuickCommandById``, ``editQuickCommand``), Seiten fuer Kurzbefehle.
* Tasshack ``dreame/device.py`` (``reload_shortcuts``, ``start_shortcut``,
  ``call_shortcut_action``) und ``types.py`` (``Shortcut``, ``ShortcutTask``).

Protokoll:
* Aktion ``siid 4 / aiid 8``, Eingabe ``piid 10`` = JSON-String
  ``{"cmd": <Befehl>, "params": {...}}``.
* ``GET_COMMANDS`` -> ``out[0].value`` = JSON-Liste ``[{"id", "name"(Base64), ...}]``.
* ``GET_COMMAND_BY_ID`` mit ``{"id": n}`` -> ``out[0].value`` = JSON-Liste von
  Durchgaengen, jeder Durchgang eine Liste von Eintraegen.
* ``EDIT_COMMAND`` mit ``type`` 1 = anlegen (id, name, tasks, mapId),
  2 = Aufgaben aendern (id, tasks, mapId), 3 = umbenennen (id, name),
  4 = loeschen (id). Erfolg: ``out[0].value == "0"``.
* Property ``siid 4 / piid 48`` hat die Liste (wie ``GET_COMMANDS``).
* Start: ``START_CUSTOM`` (siid 4 / aiid 1) mit ``piid 1 = 25`` (SHORTCUT) und
  ``piid 10`` = ID als Text. Das macht Tasshack ueber Button oder
  ``vacuum_start_shortcut``.
* Eintrag fuer einen Raum bei Modellen mit 32 Wasserstufen (r9540h:
  ``show32WaterLevel`` in der Plugin-config): ``[raum, saug, wasser, wdh, modus, wisch]``
  mit Wasser als Feuchtigkeitswert (Tasshack: 5/16/27) und ``wisch = 1``.
  Das Plugin legt neue IDs ab 32 an; Tasshack erlaubt 25..128.
"""
from __future__ import annotations

import base64
import json
from typing import Any, Iterable

from problem import Problem, invalid

SIID = 4
AIID = 8
PIID_DATA = 10
PROP_PIID = 48
START_STATUS = 25

ID_FIRST = 32
ID_LAST = 128
MAX_NAME = 20          # Plugin: "Shortcut name cannot exceed 20 characters."
MAX_ROOMS = 32

SUCTION_RANGE = range(0, 4)
TIMES_RANGE = range(1, 4)
WETNESS_RANGE = range(1, 33)
MOPPING_DEFAULT = 1


def command_value(cmd: str, params: dict | None = None) -> str:
    """Wert fuer ``piid 10``: ``{"cmd":..., "params":{...}}`` kompakt."""
    return json.dumps({"cmd": cmd, "params": params or {}}, separators=(",", ":"), ensure_ascii=False)


def action_params(did: str, cmd: str, params: dict | None = None) -> dict:
    return {
        "did": str(did),
        "siid": SIID,
        "aiid": AIID,
        "in": [{"piid": PIID_DATA, "value": command_value(cmd, params)}],
    }


def start_params(did: str, shortcut_id: int) -> dict:
    """START_CUSTOM mit Status SHORTCUT: wie Tasshack ``start_shortcut``."""
    return {
        "did": str(did),
        "siid": 4,
        "aiid": 1,
        "in": [
            {"piid": 1, "value": START_STATUS},
            {"piid": 10, "value": str(int(shortcut_id))},
        ],
    }


def encode_name(name: str) -> str:
    return base64.b64encode(name.encode("utf-8")).decode("ascii")


def decode_name(raw: Any) -> str:
    if not isinstance(raw, str) or not raw:
        return ""
    try:
        return base64.b64decode(raw, validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return raw


def clean_name(name: Any) -> str:
    text = str(name or "").strip()
    if not text:
        raise Problem("name_empty", "leerer Name")
    if len(text) > MAX_NAME:
        raise Problem("name_too_long", f"Name zu lang (höchstens {MAX_NAME} Zeichen)", max=MAX_NAME)
    return text


def out_value(response: Any) -> str | None:
    """``out[0].value`` aus einer Aktionsantwort (auch unter ``result``)."""
    if not isinstance(response, dict):
        return None
    if isinstance(response.get("result"), dict):
        response = response["result"]
    out = response.get("out")
    if isinstance(out, list) and out and isinstance(out[0], dict):
        value = out[0].get("value")
        return None if value is None else str(value)
    return None


def result_ok(response: Any) -> bool:
    """Aenderung erfolgreich: aeusserer Code 0 und ``out[0].value == '0'``."""
    if not isinstance(response, dict):
        return False
    if response.get("code") not in (0, None):
        return False
    return out_value(response) == "0"


def parse_list(value: Any) -> list[dict]:
    """Liste der Kurzbefehle aus Property 4.48 oder ``GET_COMMANDS``."""
    if isinstance(value, str):
        if not value.strip():
            return []
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if not isinstance(value, list):
        return []
    items: list[dict] = []
    for entry in value:
        if not isinstance(entry, dict) or "id" not in entry:
            continue
        try:
            sid = int(entry["id"])
        except (TypeError, ValueError):
            continue
        state = entry.get("state")
        item = {
            "id": sid,
            "name": decode_name(entry.get("name")),
            "running": state in ("0", "1", 0, 1) if state is not None else False,
        }
        if entry.get("mapId") is not None:
            item["map_id"] = map_id_value(entry["mapId"])
        items.append(item)
    items.sort(key=lambda x: x["id"])
    return items


def parse_tasks(value: Any) -> list[list[list[int]]]:
    """Durchgaenge eines Kurzbefehls aus ``GET_COMMAND_BY_ID``; ungueltig: leer."""
    if isinstance(value, str):
        if not value.strip():
            return []
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if not isinstance(value, list):
        return []
    tasks: list[list[list[int]]] = []
    for stage in value:
        if not isinstance(stage, list):
            return []
        items = []
        for item in stage:
            if not isinstance(item, list) or len(item) < 5:
                return []
            items.append([int(v) for v in item])
        tasks.append(items)
    return tasks


def tasks_to_rooms(tasks: list[list[list[int]]]) -> dict:
    """Lesbare Sicht: Raeume des ersten Durchgangs. ``editable`` nur, wenn nichts verloren geht.

    Nur Raumeintraege eines einzigen Durchgangs lassen sich ohne Verlust
    bearbeiten; Zonen (-2), ganze Wohnung (-1) und mehrere Durchgaenge
    zeigt die Oberflaeche an, ueberschreibt sie aber nicht.
    """
    rooms: list[dict] = []
    editable = len(tasks) == 1
    for stage in tasks:
        for item in stage:
            if item[0] < 0:
                editable = False
                continue
            rooms.append(
                {
                    "id": item[0],
                    "suction": item[1],
                    "water": item[2],
                    "times": item[3],
                    "mode": item[4],
                    "extra": item[5:],
                }
            )
    return {"rooms": rooms, "stages": len(tasks), "editable": editable and bool(rooms)}


def _int(value: Any, what: str, field: str) -> int:
    if isinstance(value, bool):
        raise invalid(field, f"ungültiger Wert für {what}")
    try:
        return int(value)
    except (TypeError, ValueError):
        raise invalid(field, f"ungültiger Wert für {what}") from None


def room_item(room: dict, *, modes: Iterable[int], wetness: bool) -> list[int]:
    """Ein Raumeintrag ``[raum, saug, wasser, wdh, modus, wisch]`` aus UI-Werten."""
    rid = _int(room.get("id"), "Raum-ID", "room")
    if rid <= 0:
        raise invalid("room", "ungültige Raum-ID")
    suction = _int(room.get("suction"), "Saugstufe", "suction")
    if suction not in SUCTION_RANGE:
        raise invalid("suction", "Saugstufe muss 0 bis 3 sein")
    times = _int(room.get("times", 1), "Wiederholungen", "times")
    if times not in TIMES_RANGE:
        raise invalid("times", "Wiederholungen müssen 1 bis 3 sein")
    water = _int(room.get("water"), "Wasser", "water")
    if wetness:
        if water not in WETNESS_RANGE:
            raise invalid("water", "Wasser muss 1 bis 32 sein")
    elif water not in range(1, 5):
        raise invalid("water", "Wasser außerhalb des bekannten Bereichs")
    mode = _int(room.get("mode"), "Modus", "mode")
    if mode not in set(modes):
        raise invalid("mode", "unbekannter Reinigungsmodus")
    extra = room.get("extra")
    if isinstance(extra, list) and extra:
        wisch = [_int(v, "Zusatzwert", "extra") for v in extra]
    else:
        wisch = [MOPPING_DEFAULT]
    return [rid, suction, water, times, mode, *wisch]


def build_tasks(rooms: list[dict], *, modes: Iterable[int], wetness: bool) -> list[list[list[int]]]:
    """Ein Durchgang mit den Raeumen in der gegebenen Reihenfolge (ohne Duplikate)."""
    if not isinstance(rooms, list) or not rooms:
        raise Problem("no_rooms_selected", "keine Räume ausgewählt")
    if len(rooms) > MAX_ROOMS:
        raise Problem("too_many_rooms", "zu viele Räume")
    modes = list(modes)
    items: list[list[int]] = []
    seen: set[int] = set()
    for room in rooms:
        item = room_item(room if isinstance(room, dict) else {}, modes=modes, wetness=wetness)
        if item[0] in seen:
            raise invalid("room", f"Raum {item[0]} doppelt")
        seen.add(item[0])
        items.append(item)
    return [items]


def next_id(used: Iterable[int]) -> int:
    taken = set(used)
    for sid in range(ID_FIRST, ID_LAST + 1):
        if sid not in taken:
            return sid
    raise Problem("no_free_shortcut", "keine freie Kurzbefehl-ID mehr")


def check_id(value: Any) -> int:
    sid = _int(value, "ID", "id")
    if sid < ID_FIRST or sid > ID_LAST:
        raise invalid("id", "ID außerhalb des Bereichs")
    return sid


def map_id_value(value: Any) -> int:
    """Karten-ID; ``-1`` wie im Plugin, wenn keine gespeicherte Karte bekannt ist."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return -1
    return n if n > 0 else -1


def edit_create(sid: int, name: str, tasks: list, map_id: Any) -> dict:
    return {
        "id": check_id(sid),
        "name": encode_name(clean_name(name)),
        "tasks": tasks,
        "type": 1,
        "mapId": map_id_value(map_id),
    }


def edit_tasks(sid: int, tasks: list, map_id: Any) -> dict:
    return {"id": check_id(sid), "tasks": tasks, "type": 2, "mapId": map_id_value(map_id)}


def edit_rename(sid: int, name: str) -> dict:
    return {"id": check_id(sid), "name": encode_name(clean_name(name)), "type": 3}


def edit_delete(sid: int) -> dict:
    return {"id": check_id(sid), "type": 4}


# ------------------------------------------------------------ UI <-> Roboterwerte
WATER_LEVELS = ("low", "medium", "high")
SUCTION_LEVELS = ("quiet", "standard", "strong", "turbo")


def water_to_value(level: Any, wetness: dict[str, int] | None) -> int:
    """UI-Stufe (low/medium/high) -> Wert im Eintrag.

    Modelle mit Feuchtigkeitswert (r9540h): Tasshack-Werte (5/16/27).
    Sonst **Annahme** nach Tasshack ``reload_shortcuts``
    (``water_volume = item[2] - 1`` fuer 2..4): Stufe + 1.
    """
    level = str(level or "").lower()
    if level not in WATER_LEVELS:
        raise invalid("water", "Wasser muss low, medium oder high sein")
    if wetness:
        return int(wetness[level])
    return WATER_LEVELS.index(level) + 2


def water_from_value(value: int, wetness: dict[str, int] | None) -> str | None:
    if wetness:
        if value <= 0:
            return None
        return "low" if value < 6 else "high" if value > 26 else "medium"
    if 2 <= value <= 4:
        return WATER_LEVELS[value - 2]
    return None


def rooms_from_ui(
    rooms: Any, *, mode_values: dict[str, int], wetness: dict[str, int] | None
) -> list[list[list[int]]]:
    """Raumliste der Oberflaeche -> ``tasks`` fuer EDIT_COMMAND.

    Jeder Raum: ``{id, suction: quiet|standard|strong|turbo, water: low|medium|high,
    times: 1..3, mode: <Modusname klein>}``.
    """
    if not isinstance(rooms, list):
        raise Problem("no_rooms_selected", "keine Räume ausgewählt")
    modes_lower = {k.lower(): v for k, v in mode_values.items()}
    converted = []
    for room in rooms:
        if not isinstance(room, dict):
            raise invalid("room", "ungültiger Raum")
        suction = str(room.get("suction") or "").lower()
        if suction not in SUCTION_LEVELS:
            raise invalid("suction", "unbekannte Saugstufe")
        mode = str(room.get("mode") or "").lower()
        if mode not in modes_lower:
            raise invalid("mode", "unbekannter Reinigungsmodus")
        converted.append(
            {
                "id": room.get("id"),
                "suction": SUCTION_LEVELS.index(suction),
                "water": water_to_value(room.get("water"), wetness),
                "times": room.get("times", 1),
                "mode": modes_lower[mode],
                "extra": room.get("extra"),
            }
        )
    return build_tasks(converted, modes=modes_lower.values(), wetness=bool(wetness))


def rooms_to_ui(view: dict, *, mode_values: dict[str, int], wetness: dict[str, int] | None) -> list[dict]:
    """Umkehrung fuer die Anzeige; unbekannte Werte bleiben ``None`` statt zu raten."""
    names = {v: k.lower() for k, v in mode_values.items()}
    out = []
    for room in view.get("rooms", []):
        out.append(
            {
                "id": room["id"],
                "suction": SUCTION_LEVELS[room["suction"]] if 0 <= room["suction"] < 4 else None,
                "water": water_from_value(room["water"], wetness),
                "times": room["times"],
                "mode": names.get(room["mode"]),
                "extra": room["extra"],
            }
        )
    return out
