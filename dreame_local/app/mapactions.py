"""Nutzlasten fuer Karten-Aktionen (siid 6 / aiid 2, piid 4 = JSON-String).

Reine Funktionen ohne aiohttp, damit sie ohne Roboter testbar sind.

Quelle: Geraete-Plugin des MOVA Z60 Ultra Roller (``index.android.bundle``,
versionCode 1242) aus der APK-Analyse MOVA Home 1.6.9. Gelesen, **nicht am
Roboter geprueft**. Nutzlast-Tabelle: Projektordner docs/MAP-ACTIONS.md (nicht im Repo). Hier steht nur, was belegt ist.
"""
from __future__ import annotations

import base64
import json
from typing import Any, Iterable

import mapblob
from problem import Problem, invalid
import roomattrs

SIID = 6
AIID = 2
PIID = 4

ROTATIONS = (0, 90, 180, 270)
# Werte aus seg_inf der Archivdaten (siehe roomattrs): material 1 = Holz, 2 = Fliese;
# direction 0 = horizontal, 1 = vertikal. Andere Werte sind nicht belegt und werden abgelehnt.
MATERIALS = (1, 2)
# Weitere Bodenarten nach Tasshack (types.py DreameVacuumFloorMaterial): 0 kein Material,
# 5 Mittel- bis Hochflorteppich, 6 Kurzflorteppich, 7 Teppich. Am MOVA r9540h nicht geprueft.
MATERIAL_NONE = 0
CARPET_MATERIALS = (5, 6, 7)
DIRECTIONS = (0, 1)


def _room_ids(values: Iterable[Any]) -> list[int]:
    """Raum-IDs als positive ganze Zahlen, Reihenfolge erhalten, ohne Duplikate."""
    out: list[int] = []
    for v in values:
        if isinstance(v, bool):
            raise invalid("room", f"ungueltige Raum-ID: {v!r}")
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise invalid("room", f"ungueltige Raum-ID: {v!r}") from None
        if n <= 0:
            raise invalid("room", f"ungueltige Raum-ID: {v!r}")
        if n not in out:
            out.append(n)
    return out


def _map_id(value: Any) -> int:
    if isinstance(value, bool):
        raise invalid("map", "ungueltige Karten-ID")
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise invalid("map", "ungueltige Karten-ID") from None
    if n <= 0:
        raise invalid("map", "ungueltige Karten-ID")
    return n


ROOM_TYPES = tuple(range(16))  # Codes nach Tasshack SEGMENT_TYPE_CODE_TO_NAME (0..15), fuer den MOVA ungeprueft


def name_b64(raw: Any) -> str:
    """Raumname aus ``seg_inf[].name`` als Base64: gueltiges Base64 bleibt, Klartext wird kodiert."""
    if not isinstance(raw, str) or not raw.strip():
        return ""
    try:
        base64.b64decode(raw, validate=True).decode("utf-8")
        return raw
    except (ValueError, UnicodeDecodeError):
        return base64.b64encode(raw.encode("utf-8")).decode("ascii")


def hidden_rooms(info: dict | None) -> list[int]:
    """Aktuell ausgeblendete Raeume (``delsr`` im Karten-JSON). Fehlt es: leer.

    Annahme: ``delsr`` steht auf oberster Ebene des Karten-JSON (``info``).
    """
    value = (info or {}).get("delsr")
    if not isinstance(value, list):
        return []
    try:
        return _room_ids(value)
    except ValueError:
        return []


def neighbor_ids(info: dict | None, room_id: Any) -> list[int] | None:
    """Benachbarte Raum-IDs aus ``seg_inf[<Raum>].nei_id``; None, wenn nicht vorhanden."""
    seg = (info or {}).get("seg_inf")
    entry = seg.get(str(room_id)) if isinstance(seg, dict) else None
    value = entry.get("nei_id") if isinstance(entry, dict) else None
    if not isinstance(value, list):
        return None
    try:
        return _room_ids(value)
    except ValueError:
        return None


def merge_adjacency(info: dict | None, a: Any, b: Any) -> bool | None:
    """Sind zwei Raeume laut ``nei_id`` benachbart? None, wenn keine Nachbarschaftsdaten da sind.

    True, sobald einer der beiden den anderen nennt; False nur, wenn Daten vorliegen und keiner
    den anderen nennt. Dass Nachbarschaft Voraussetzung fuers Zusammenfuehren ist, ist eine
    Vermutung (ein Fehlschlag mit piid 6 = 1); das Ergebnis dient nur einer Warnung.
    """
    na, nb = neighbor_ids(info, a), neighbor_ids(info, b)
    if na is None and nb is None:
        return None
    try:
        ia, ib = int(a), int(b)
    except (TypeError, ValueError):
        return None
    return ib in (na or []) or ia in (nb or [])


def update_hidden(current: Iterable[Any], room_id: Any, hidden: bool) -> list[int]:
    """Neue ``delsr``-Liste: Raum hinzufuegen (ausblenden) oder entfernen (einblenden).

    Die Liste ersetzt auf dem Roboter die bisherige; sie muss deshalb vollstaendig sein.
    """
    ids = _room_ids(current)
    rid = _room_ids([room_id])[0]
    if hidden:
        if rid not in ids:
            ids.append(rid)
    else:
        ids = [i for i in ids if i != rid]
    return ids


def build_map_payload(action: str, **args: Any) -> dict:
    """Nutzlast (Dict) fuer eine Karten-Aktion. Wirft ValueError bei ungueltiger Eingabe."""
    if action == "hide_rooms":
        return {"delsr": _room_ids(args.get("ids") or [])}
    if action == "select_map":
        return {"sm": {}, "mapid": _map_id(args.get("map_id"))}
    if action == "save_map":
        return {"hsm": {}, "mapid": _map_id(args.get("map_id"))}
    if action == "delete_map":
        # Mit Karten-ID; ohne ID sendet das Plugin {"cm":{}} (Firmware-abhaengig).
        if args.get("map_id") in (None, "", -1):
            return {"cm": {}}
        return {"cm": {}, "mapid": _map_id(args["map_id"])}
    if action == "rename_map":
        name = str(args.get("name") or "").strip()
        if not name:
            raise Problem("name_empty", "leerer Kartenname")
        return {"nrism": {str(_map_id(args.get("map_id"))): {"name": name}}}
    if action == "rotate_map":
        try:
            angle = int(args.get("angle"))
        except (TypeError, ValueError):
            raise invalid("angle", "ungueltiger Drehwinkel") from None
        if angle not in ROTATIONS:
            raise invalid("angle", "Drehwinkel nur 0, 90, 180 oder 270")
        return {"smra": {str(_map_id(args.get("map_id"))): {"ra": angle}}}
    if action == "set_floor":
        rid = _room_ids([args.get("id")])[0]
        try:
            material = int(args.get("material"))
        except (TypeError, ValueError):
            raise invalid("floor", "ungueltige Bodenart") from None
        map_id = _map_id(args.get("map_id"))
        if material in MATERIALS:
            try:
                direction = int(args.get("direction"))
            except (TypeError, ValueError):
                raise invalid("floor", "ungueltige Bodenart") from None
            if direction not in DIRECTIONS:
                raise invalid("direction", "Richtung nur 0 oder 1")
            return {"nsm": {str(rid): {"material": material, "direction": direction}}, "mapid": map_id}
        if material == MATERIAL_NONE:
            return {"nsm": {str(rid): {"material": 0}}, "mapid": map_id}
        if material in CARPET_MATERIALS:
            # Tasshack (map.py ``floor_material`` und ``set_segment_floor_material``): Teppichtypen gehen
            # als nsm-Material 7 (bzw. 6 beim Wechsel von Flor- auf Teppich) plus ``carpetmaterial.roomcpt``.
            old = args.get("old_material")
            old = int(old) if isinstance(old, (int, float)) and not isinstance(old, bool) else None
            if old == material:
                return {"nsm": {str(rid): {"material": material}}, "mapid": map_id}
            if material in (5, 6):
                carpet, sent = material, 7
            elif old in (5, 6):
                carpet, sent = 7, 6
            else:
                return {"nsm": {str(rid): {"material": 7}}, "mapid": map_id}
            return {"nsm": {str(rid): {"material": sent}}, "carpetmaterial": {"roomcpt": [[rid, carpet]]},
                    "mapid": map_id}
        raise invalid("floor", "Bodenart nur 0, 1, 2, 5, 6 oder 7")
    if action == "set_room_type":
        # Repo-Form von nsr (wie beim Umbenennen): der bisherige Name und Index werden mitgesendet,
        # damit nur der Typ wechselt. Wirkung am Roboter noch nicht belegt.
        rid = _room_ids([args.get("id")])[0]
        try:
            rtype, index = int(args.get("type")), int(args.get("index") or 0)
        except (TypeError, ValueError):
            raise invalid("type", "ungueltiger Raumtyp") from None
        if rtype not in ROOM_TYPES:
            raise invalid("type", "Raumtyp nur 0 bis 15")
        if index < 0:
            raise invalid("index", "ungueltiger Index")
        name = name_b64(args.get("name"))
        if not name:
            raise Problem("room_without_name", "Raum hat keinen Namen; zuerst benennen")
        return {"nsr": {str(rid): {"name": name, "type": rtype, "index": index}},
                "mapid": _map_id(args.get("map_id"))}
    if action == "merge":
        ids = _room_ids(args.get("ids") or [])
        if len(ids) != 2:
            raise Problem("two_rooms_required", "genau zwei Räume auswählen")
        return {"msr": ids, "mapid": _map_id(args.get("map_id"))}
    if action == "split":
        line = [int(round(float(v))) for v in (args.get("line") or [])]
        if len(line) != 4:
            raise invalid("line", "Teilungslinie fehlt")
        rid = _room_ids([args.get("id")])[0]
        return {"dsrid": line + [rid], "mapid": _map_id(args.get("map_id"))}
    if action == "rename":
        # nsr mit Typ und Index 0 wie bisher; der Name geht als Base64.
        name = str(args.get("name") or "").strip()
        if not name:
            raise Problem("name_empty", "leerer Raumname")
        rid = _room_ids([args.get("id")])[0]
        return {"nsr": {str(rid): {"name": base64.b64encode(name.encode("utf-8")).decode("ascii"), "type": 0, "index": 0}},
                "mapid": _map_id(args.get("map_id"))}
    if action == "zones":
        def boxes(key: str) -> list[list[int]]:
            return [[int(round(float(v))) for v in box[:4]] for box in (args.get(key) or [])]
        vw = {"line": boxes("walls"), "rect": boxes("zones"), "mop": boxes("no_mops")}
        extras = args.get("extras")
        if isinstance(extras, dict):
            vw.update({k: extras[k] for k in ("nocpt", "addcpt") if isinstance(extras.get(k), list)})
        return {"vw": vw}
    raise invalid("action", f"unbekannte Karten-Aktion: {action}")


SUCTION_RANGE = (0, 3)
WETNESS_RANGE = (1, 32)
TIMES_RANGE = (1, 3)
ROUTES = (1, 2, 3)      # je Raum: 1 Standard, 2 Intensiv, 3 Tief (Tasshack ``DreameVacuumCleaningRoute``; 4 Schnell nur global)
MODE_MOP = 1
MODE_CODES = (0, 1, 2)  # je Raum: 0 nur Saugen, 1 nur Wischen, 2 Wischen und Saugen (roomattrs.MODE)


def _int_in(value: Any, low: int, high: int, what: str, field: str) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise invalid(field, f"{what}: Zahl erwartet") from None
    if not low <= v <= high:
        raise invalid(field, f"{what}: nur {low} bis {high}")
    return v


def build_cleanset(frame_cleanset: Any, changes: dict[Any, dict]) -> dict:
    """Nutzlast ``{"customeClean": [[Raum, Saug, Feuchte, Wdh, Modus, Wischeinst.]...]}`` fuer die Raumwerte
    der Individuellen Reinigung.

    Form wie Tasshack ``editor.cleanset`` / ``set_cleanset`` (``update_map_data_async({"customeClean": ...})``):
    Raum, Saugstufe 0..3, Feuchtigkeit 1..32, Wiederholungen 1..3, Modus 0..2, Wischeinstellung. Das Feld
    "Reihenfolge" (Position 3 im Frame) wird nicht mitgesendet. Alle Raeume aus dem letzten Frame-``cleanset``
    gehen mit, nur die Felder in ``changes`` werden ersetzt; Raeume ohne Frame-Werte werden nicht erfunden.
    """
    current = roomattrs.parse_cleanset(frame_cleanset)
    if not current:
        raise Problem("room_values_unknown", "Keine Raumwerte vom Roboter bekannt: zuerst die Karte aktualisieren")
    rows = {}
    for rid, v in current.items():
        if len(v) < 5 or not all(isinstance(x, (int, float)) for x in v[:5]):
            raise Problem("room_values_incomplete", f"Raum {rid}: Raumwerte unvollstaendig", room=rid)
        wet = roomattrs.effective_wetness(v)
        if wet is None:
            raise Problem("room_values_incomplete", f"Raum {rid}: Feuchtigkeit nicht lesbar", room=rid)
        row = [int(rid), int(v[0]), wet, int(v[2]), int(v[4])]
        if len(v) > 5 and isinstance(v[5], (int, float)):
            row.append(int(v[5]))
        rows[int(rid)] = row
    for key, ch in (changes or {}).items():
        rid = int(key)
        if rid not in rows:
            raise Problem("room_values_incomplete", f"Raum {rid} hat keine Raumwerte am Roboter", room=rid)
        row = rows[rid]
        if ch.get("suction") is not None:
            row[1] = _int_in(ch["suction"], *SUCTION_RANGE, "Saugstufe", "suction")
        if ch.get("wetness") is not None:
            row[2] = _int_in(ch["wetness"], *WETNESS_RANGE, "Feuchtigkeit", "wetness")
            if len(row) > 5 and row[5] > 0:
                # Tasshack ``set_segment_wetness_level``: Wasser- und Effekt-Halbbyte der Wischeinstellung auf 0,
                # nur die Route (unterstes Halbbyte) bleibt.
                row[5] &= 0x0F
        if ch.get("times") is not None:
            row[3] = _int_in(ch["times"], *TIMES_RANGE, "Wiederholungen", "times")
        if ch.get("mode") is not None:
            row[4] = _int_in(ch["mode"], MODE_CODES[0], MODE_CODES[-1], "Modus", "mode")
        if ch.get("route") is not None:
            route = _int_in(ch["route"], ROUTES[0], ROUTES[-1], "Route", "route")
            if row[4] != MODE_MOP:
                raise Problem("route_only_mopping", "Route gibt es je Raum nur im Modus Wischen")
            if len(row) < 6:
                raise Problem("room_values_incomplete", f"Raum {rid}: keine Wischeinstellung am Roboter bekannt", room=rid)
            # Tasshack ``set_segment_cleaning_route``: oberstes Halbbyte 0, unterstes = Route.
            row[5] = (row[5] & 0x0F0) | route
    # Reihenfolge wie im Frame (so sendet sie auch die HA-Integration, am Trace belegt), nicht nach ID sortiert
    return {"customeClean": list(rows.values())}


def cleanset_values(frame_cleanset: Any) -> dict[int, dict[str, int | None]]:
    """Je Raum die aenderbaren Werte des Frames, mit denselben Namen wie ``changes`` in :func:`build_cleanset`."""
    out = {}
    for rid, v in roomattrs.parse_cleanset(frame_cleanset).items():
        if len(v) < 5:
            continue
        mop = v[5] if len(v) > 5 and isinstance(v[5], (int, float)) else None
        out[rid] = {"suction": v[0], "wetness": roomattrs.effective_wetness(v), "times": v[2], "mode": v[4],
                    "route": int(mop) & 15 if mop is not None else None}
    return out


def apply_cleanset(frame_cleanset: Any, changes: dict[Any, dict]) -> dict[str, list]:
    """Frame-``cleanset`` so, wie es nach den (schon geprueften) ``changes`` aussehen muss; Eingabe bleibt unveraendert."""
    out = {str(rid): list(v) for rid, v in roomattrs.parse_cleanset(frame_cleanset).items()}
    for key, ch in changes.items():
        v = out.get(str(key))
        if v is None or len(v) < 5:
            continue
        for name, at in (("suction", 0), ("wetness", 1), ("times", 2), ("mode", 4)):
            if ch.get(name) is not None:
                v[at] = int(ch[name])
        if len(v) > 5 and isinstance(v[5], (int, float)):
            # Wischeinstellung wie in build_cleanset
            if ch.get("wetness") is not None and v[5] > 0:
                v[5] = int(v[5]) & 0x0F
            if ch.get("route") is not None:
                v[5] = (int(v[5]) & 0x0F0) | int(ch["route"])
    return out


def order_ids(info: dict | None) -> list[int]:
    """Raum-IDs aus ``cleanareaorder`` der Kartenliste (``[{"<id>": Position}, ...]``), nach Position sortiert."""
    items: list[tuple[int, int]] = []
    for item in (info or {}).get("cleanareaorder") or []:
        if isinstance(item, dict):
            for k, pos in item.items():
                if str(k).isdigit() and isinstance(pos, (int, float)) and not isinstance(pos, bool):
                    items.append((int(pos), int(k)))
    return [rid for _, rid in sorted(items)]


def build_order(info: dict | None, ids: Any) -> dict:
    """Nutzlast ``{"cleanareaorder":[{"<id>":1},{"<id>":2},...]}`` (am HA-Trace belegt: alle Raeume der Liste, Positionen ab 1).

    ``ids`` ist die neue Reihenfolge; sie muss genau die Raeume der bisherigen ``cleanareaorder`` enthalten.
    """
    current = order_ids(info)
    if not current:
        raise Problem("order_unknown", "Keine Reinigungsreihenfolge am Roboter bekannt: zuerst die Karte aktualisieren")
    raw = list(ids or [])
    new = _room_ids(raw)
    if len(new) != len(raw) or sorted(new) != sorted(current):
        raise Problem("order_mismatch", "Die Reihenfolge muss genau die Räume der bisherigen Reihenfolge enthalten")
    return {"cleanareaorder": [{str(rid): pos} for pos, rid in enumerate(new, 1)]}


def to_action_params(did: str, payload: dict) -> dict:
    """Parameter fuer ``send("action", ...)``: siid 6 / aiid 2 / piid 4 = JSON."""
    return {
        "did": did,
        "siid": SIID,
        "aiid": AIID,
        "in": [{"piid": PIID, "value": json.dumps(payload, separators=(",", ":"))}],
    }


def result_code(result: Any) -> int | None:
    """ResultCode (piid 6) aus der Antwort einer Karten-Aktion, sonst None.

    Praxistest 2026-12-12: 0 = angenommen (danach folgt ein Karten-Upload),
    1 = abgelehnt (kein Upload). Der aeussere ``code`` 0 heisst nur "zugestellt".
    """
    if not isinstance(result, dict):
        return None
    for item in result.get("out") or []:
        if isinstance(item, dict) and item.get("piid") == 6:
            try:
                return int(item.get("value"))
            except (TypeError, ValueError):
                return None
    return None


def rejection(result: Any) -> Problem | None:
    """Fehler, wenn der Roboter die Aenderung abgelehnt hat, sonst None."""
    code = result_code(result)
    if code is None or code == 0:
        return None
    return Problem("map_change_rejected",
                   f"Der Roboter hat die Änderung abgelehnt (Ergebnis {code}). Es folgt keine neue Karte.", result=code)


def saved_maps(slot9_text: str) -> tuple[list[int], int | None]:
    """Gespeicherte Karten aus der Kartenliste (Slot 9): (IDs, curr_id).

    ``mapstr`` enthaelt je Karte ein ``map``-Frame, dessen erste zwei Bytes die
    Karten-ID sind.
    """
    entries, curr = mapblob.map_list(slot9_text)
    return list(dict.fromkeys(e["id"] for e in entries if e["id"])), curr


def current_is_saved(slot9_text: str) -> bool:
    """Steht die aktuelle Karte (``curr_id``) in der Liste der gespeicherten Karten?

    Nach einer Kartierung auf einer neuen Etage meldet der Roboter eine ``curr_id``,
    zu der es noch keinen ``mapstr``-Eintrag gibt (ungespeicherte Live-Karte).
    Ohne lesbare Liste oder ohne ``curr_id`` gilt die Karte als gespeichert, damit sich
    das bisherige Verhalten nicht aendert.
    """
    return mapblob.current_is_listed(*mapblob.map_list(slot9_text))


def saved_map_infos(slot9_text: str) -> list[dict]:
    """Je Karte der Liste: ``id`` (aus dem Frame), ``name`` und ``angle`` des mapstr-Eintrags.

    Belegt durch einen Eintrag am Roboter: ``{'id': 0, 'name': '', 'angle': '270'}``
    (``angle`` als Text). Das ``id`` des Eintrags ist nicht die Karten-ID; die kommt
    weiter aus dem Frame. Unbekannte Winkel ergeben ``angle`` = None.
    """
    return map_infos(mapblob.map_list(slot9_text)[0])


def map_infos(entries: list[dict]) -> list[dict]:
    """Wie :func:`saved_map_infos`, aus den Eintraegen von ``mapblob.map_list``."""
    out: list[dict] = []
    seen: set[int] = set()
    for entry in entries:
        mid = entry["id"]
        if not mid or mid in seen:
            continue
        seen.add(mid)
        try:
            angle = int(entry.get("angle"))
        except (TypeError, ValueError):
            angle = None
        name = entry.get("name")
        out.append({"id": mid, "name": name if isinstance(name, str) else "",
                    "angle": angle if angle in ROTATIONS else None})
    return out
