"""Befehle der Oberflaeche an den Roboter: Karte und Raeume, Raumlisten, Einzelbefehle.

Kennt kein HTTP: Jede Aktion bekommt den JSON-Koerper der Anfrage als Dict und liefert das Dict der
Antwort (``ok``, bei Ablehnung ``error`` mit ``code`` und ``params``, siehe ``problem``). Nutzlasten entstehen in ``mapactions`` und ``shortcuts``.
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from device import Device, WETNESS_VALUES, wetness_name
import events
from fsutil import write_atomic
import mapactions
from mapmodel import MapModel
from problem import Problem, RobotRejected, describe, failure, invalid
import shortcuts

log = logging.getLogger("actions")

START_CUSTOM = (4, 1)
# Die Nutzlast nennt keine Karte: Der Roboter wendet sie auf die Karte an, auf der er arbeitet.
CURRENT_MAP_ONLY = {"hide_room", "zones", "set_order", "set_cleanset", "clean", "zone_clean"}
MODE_ROOMS, MODE_ZONES, MODE_FAST_MAP = 18, 19, 21


def _rejected(result: Any) -> bool:
    return isinstance(result, dict) and result.get("code") not in (0, None)


def _answer(result: Any) -> dict[str, Any]:
    if _rejected(result):
        return failure(RobotRejected("den Befehl", result["code"]), result=result)
    return {"ok": True, "result": result}


async def command(dev: Device, body: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Einzelbefehl ``action``, ``method``, ``set`` oder ``get``: (Antwort, HTTP-Status)."""
    try:
        if "action" in body:
            action = str(body["action"])
            res = await dev.action("charge" if action == "return_to_base" else action)
        elif "method" in body:
            res = await dev.send(str(body["method"]), body.get("params"))
        elif "set" in body:
            res = await dev.set_named(str(body["set"]), body.get("value"))
        elif "get" in body:
            res = await dev.get_properties(list(body["get"]))
        else:
            return failure(invalid("action", "action|method|set|get fehlt")), 400
        failed = next((r for r in (res if isinstance(res, list) else [res]) if _rejected(r)), None)
        if failed:
            return failure(RobotRejected("den Befehl", failed["code"]), result=res), 200
        return {"ok": True, "result": res}, 200
    except Exception as exc:
        return failure(exc), 500


class RoomActions:
    """Aktionen der Seite „Karte & Raeume“ (``/api/rooms/action``)."""

    def __init__(self, device: Device, maps: MapModel) -> None:
        self.dev = device
        self.maps = maps
        self._cleanset_lock = asyncio.Lock()
        # Ohne geladene Karte moeglich
        self._direct = {"request_map": self._request_map, "clear_path": self._clear_path, "fast_map": self._fast_map}
        # Eigene Befehle; bekommen die Karten-ID
        self._commands = {"clean": self._clean, "zone_clean": self._zone_clean, "backup_map": self._backup}
        # Aenderungen an der Karte (siid 6 / aiid 2): liefern nur die Nutzlast
        self._edits = {
            "rename": self._from_body, "select_map": self._from_body, "rename_map": self._from_body,
            "rotate_map": self._from_body, "save_map": self._from_body, "merge": self._from_body,
            "split": self._from_body, "zones": self._from_body,
            "hide_room": self._hide_room, "set_room_type": self._room_type, "set_floor": self._floor,
            "set_order": self._order, "set_cleanset": self._cleanset,
        }

    async def run(self, body: dict[str, Any]) -> dict[str, Any]:
        action = str(body.get("action") or "")
        try:
            if action in self._direct:
                return await self._direct[action](body)
            if action == "set_cleanset":
                if self.dev.snapshot().get("ha_state") in ("cleaning", "returning"):
                    raise Problem("cleaning_active", "Raumwerte lassen sich nicht während einer Reinigung ändern")
                # Nacheinander: jede Nutzlast baut auf den bestaetigten Werten der vorigen auf.
                async with self._cleanset_lock:
                    return await self._run_on_map(action, body)
            return await self._run_on_map(action, body)
        except Exception as exc:
            log.warning("Raum-Aktion fehlgeschlagen: %s", exc)
            return failure(exc)

    async def _run_on_map(self, action: str, body: dict[str, Any]) -> dict[str, Any]:
        wanted = int(body.get("map_id") or 0) or None
        # save_map darf eine noch ungespeicherte Karte nennen (siehe _from_body)
        listed = None if action == "save_map" else wanted
        m = await asyncio.to_thread(self.maps.load, "saved", listed)
        if not m:
            raise await asyncio.to_thread(self.maps.missing, listed)
        if listed and action in CURRENT_MAP_ONLY and not self.maps.is_current(m):
            raise Problem("map_not_active", f"Karte {listed} ist nicht die aktive Karte des Roboters", id=listed)
        map_id = wanted or m["map_id"]
        if action in self._commands:
            return await self._commands[action](body, map_id)
        if action not in self._edits:
            raise invalid("action", "unbekannte Aktion")
        payload = await asyncio.to_thread(self._edits[action], action, body, m.get("info") or {}, map_id)
        return await self._send_edit(action, body, map_id, payload)

    async def _send_edit(self, action: str, body: dict[str, Any], map_id: int, payload: dict) -> dict[str, Any]:
        params = mapactions.to_action_params(self.dev.did, payload)
        if body.get("dry_run"):
            # Vorschau: Nutzlast zeigen, nichts an den Roboter senden.
            return {"ok": True, "dry_run": True, "sent": False, "params": params}
        log.info("Raum-Aktion %s: %s", action, payload)
        cleanset_key = self.maps.cleanset_key()  # vor dem Senden: die Karte kann waehrenddessen wechseln
        result = await self.dev.send("action", params, timeout=20)
        events.add("room_edit", action=action, map_id=map_id, payload=events.payload(payload), result=result)
        answer = _answer(result)
        refused = mapactions.rejection(result) if answer["ok"] else None
        if refused:
            answer = failure(refused, result=result)
        if answer["ok"] and action == "rename":
            await asyncio.to_thread(self.maps.save_room_name, map_id, int(body["id"]), str(body["name"]).strip())
        elif answer["ok"] and action == "set_cleanset":
            self.maps.edits.remember(cleanset_key, self._room_values(body))
        return answer

    # ---- ohne Karte
    async def _request_map(self, body: dict[str, Any]) -> dict[str, Any]:
        frame = str(body.get("frame") or '{"frame_type":"I"}')
        result = await self.dev.raw_action(6, 1, [{"piid": 2, "value": frame}])
        events.add("map_request", result=result)
        return {"ok": True, "result": result}

    async def _clear_path(self, _body: dict[str, Any]) -> dict[str, Any]:
        # Nur lokal: verwirft die gesammelte Fahrspur, sendet nichts an den Roboter.
        self.dev.clear_map_path()
        return {"ok": True, "sent": False}

    async def _fast_map(self, _body: dict[str, Any]) -> dict[str, Any]:
        result = await self.dev.raw_action(*START_CUSTOM, [{"piid": 1, "value": MODE_FAST_MAP}])
        events.add("fast_map", result=result)
        return {"ok": True, "result": result}

    # ---- eigene Befehle
    async def _start_custom(self, mode: int, payload: dict) -> Any:
        siid, aiid = START_CUSTOM
        params = {"did": self.dev.did, "siid": siid, "aiid": aiid, "in": [
            {"piid": 1, "value": mode},
            {"piid": 10, "value": json.dumps(payload, separators=(",", ":"))},
        ]}
        await self.dev.ensure_saved_map()
        return await self.dev.send("action", params, timeout=20)

    async def _clean(self, body: dict[str, Any], _map_id: int) -> dict[str, Any]:
        ids = [int(v) for v in (body.get("ids") or [])]
        if not ids:
            raise Problem("no_rooms_selected", "keine Räume ausgewählt")
        payload = {"selects": self._selects(ids, body.get("times"), body.get("params"))}
        log.info("Raumreinigung %s", payload)
        result = await self._start_custom(MODE_ROOMS, payload)
        events.add("room_clean", ids=ids, payload=events.payload(payload), result=result)
        return _answer(result)

    def _selects(self, ids: list[int], times: Any, per_room: Any) -> list[list[int]]:
        """Je Raum [ID, Wiederholungen, Saugstufe 0..3, Feuchtigkeit 1..3, 1]; ohne Raumwert gilt der globale."""
        fan_value = self.dev.get("SUCTION_LEVEL")
        fan = int(fan_value if fan_value is not None else 2)
        water = int(self.dev.get("WATER_VOLUME") or 2)
        times = times if isinstance(times, dict) else {}
        per_room = per_room if isinstance(per_room, dict) else {}
        rows = []
        for rid in ids:
            room_fan, room_water = fan, water
            want = per_room.get(str(rid)) if isinstance(per_room.get(str(rid)), dict) else {}
            if want.get("suction") in shortcuts.SUCTION_LEVELS:
                room_fan = shortcuts.SUCTION_LEVELS.index(want["suction"])
            elif isinstance(want.get("suction"), int) and 0 <= want["suction"] <= 3:
                room_fan = want["suction"]
            if want.get("water") in shortcuts.WATER_LEVELS:
                room_water = shortcuts.WATER_LEVELS.index(want["water"]) + 1
            elif isinstance(want.get("wetness"), int) and 1 <= want["wetness"] <= 32:
                room_water = {"low": 1, "medium": 2, "high": 3}[wetness_name(want["wetness"])]
            rows.append([rid, min(3, max(1, int(times.get(str(rid)) or 1))), room_fan, room_water, 1])
        return rows

    async def _zone_clean(self, body: dict[str, Any], _map_id: int) -> dict[str, Any]:
        areas = [[int(round(float(v))) for v in area[:4]] for area in (body.get("areas") or [])]
        areas = [a for a in areas if len(a) == 4]
        if not areas:
            raise Problem("no_zones_selected", "keine Reinigungszone ausgewählt")
        payload = {"areas": areas}
        log.info("Zonenreinigung %s", payload)
        result = await self._start_custom(MODE_ZONES, payload)
        events.add("zone_clean", areas=areas, payload=events.payload(payload), result=result)
        return _answer(result)

    async def _backup(self, _body: dict[str, Any], map_id: int) -> dict[str, Any]:
        result = await self.dev.raw_action(6, 3, [{"piid": 4, "value": str(map_id)}])
        events.add("map_backup", map_id=map_id, result=result)
        return {"ok": True, "result": result}

    # ---- Nutzlasten fuer Karten-Aenderungen
    def _from_body(self, action: str, body: dict[str, Any], _info: dict, map_id: int) -> dict:
        # save_map (hsm) speichert die aktuell geladene Karte. ``map_id`` im Koerper kann die ID der neuen,
        # noch ungespeicherten Karte sein (Ereignis map_frame); Standard ist die gespeicherte Karte.
        args = {k: v for k, v in body.items() if k not in ("action", "map_id")}
        return mapactions.build_map_payload(action, map_id=map_id, **args)

    def _hide_room(self, _action: str, body: dict[str, Any], info: dict, _map_id: int) -> dict:
        # delsr ersetzt auf dem Roboter die bisherige Liste: immer die ganze Liste senden.
        ids = mapactions.update_hidden(mapactions.hidden_rooms(info), int(body.get("id")), bool(body.get("hidden")))
        return mapactions.build_map_payload("hide_rooms", ids=ids)

    @staticmethod
    def _segment(info: dict, room_id: Any) -> dict:
        seg = info.get("seg_inf")
        entry = seg.get(str(room_id)) if isinstance(seg, dict) else None
        return entry if isinstance(entry, dict) else {}

    def _room_type(self, action: str, body: dict[str, Any], info: dict, map_id: int) -> dict:
        rid = int(body.get("id"))
        entry = self._segment(info, rid)
        return mapactions.build_map_payload(action, id=rid, type=body.get("type"), index=entry.get("index"),
                                            name=entry.get("name"), map_id=map_id)

    def _floor(self, action: str, body: dict[str, Any], info: dict, map_id: int) -> dict:
        return mapactions.build_map_payload(
            action, id=body.get("id"), material=body.get("material"), direction=body.get("direction"),
            map_id=map_id, old_material=self._segment(info, body.get("id")).get("material"))

    def _order(self, _action: str, body: dict[str, Any], info: dict, _map_id: int) -> dict:
        return mapactions.build_order(info, body.get("ids"))

    def _cleanset(self, _action: str, body: dict[str, Any], _info: dict, _map_id: int) -> dict:
        # Raumwerte der Individuellen Reinigung (Tasshack set_cleanset: {"customeClean": [...]}).
        return mapactions.build_cleanset(self.maps.cleanset(), self._room_values(body))

    @staticmethod
    def _room_values(body: dict[str, Any]) -> dict:
        return body["rooms"] if isinstance(body.get("rooms"), dict) else {}


class ShortcutActions:
    """Raumlisten (Kurzbefehle) auf dem Roboter (``/api/shortcuts``)."""

    def __init__(self, device: Device, state_dir: Path) -> None:
        self.dev = device
        self._snapshot = state_dir / "shortcuts.json"
        self._actions = {"start": self._start, "save": self._save, "rename": self._rename, "delete": self._delete}

    def _wetness(self) -> dict[str, int] | None:
        return dict(WETNESS_VALUES) if self.dev.profile.wetness else None

    def _load_snapshot(self) -> list[dict]:
        try:
            data = json.loads(self._snapshot.read_text())
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save_snapshot(self, items: list[dict]) -> None:
        """Kopie fuer die Anzeige ohne Roboter; die Wahrheit bleibt der Roboter."""
        try:
            write_atomic(self._snapshot, json.dumps(items, ensure_ascii=False))
        except OSError as exc:
            log.warning("Raumlisten-Kopie nicht gespeichert: %s", exc)

    async def _call(self, cmd: str, params: dict | None = None) -> Any:
        return await self.dev.send("action", shortcuts.action_params(self.dev.did, cmd, params), timeout=15)

    async def _list(self) -> list[dict]:
        res = await self._call("GET_COMMANDS")
        if _rejected(res):
            raise RobotRejected("GET_COMMANDS", res["code"])
        value = shortcuts.out_value(res)
        if value is None:
            value = self.dev.props.get(f"{shortcuts.SIID}.{shortcuts.PROP_PIID}")
        return shortcuts.parse_list(value)

    async def read(self) -> list[dict]:
        """Liste und Details vom Roboter (GET_COMMANDS, GET_COMMAND_BY_ID)."""
        items = await self._list()
        wet, modes = self._wetness(), self.dev.profile.mode_values
        for item in items:
            try:
                det = await self._call("GET_COMMAND_BY_ID", {"id": item["id"]})
                view = shortcuts.tasks_to_rooms(shortcuts.parse_tasks(shortcuts.out_value(det)))
                item["rooms"] = shortcuts.rooms_to_ui(view, mode_values=modes, wetness=wet)
                item["stages"] = view["stages"]
                item["editable"] = view["editable"]
                item["extra"] = any(r["extra"] for r in item["rooms"])
            except Exception as exc:
                item.update(rooms=[], stages=0, editable=False, detail_problem=describe(exc))
        return items

    async def overview(self) -> dict[str, Any]:
        """Listen und Auswahlwerte; ohne Roboter der letzte bekannte Stand."""
        options = {
            "suction": list(shortcuts.SUCTION_LEVELS),
            "water": list(shortcuts.WATER_LEVELS),
            "modes": [k.lower() for k in self.dev.profile.mode_values],
            "wetness": bool(self._wetness()),
        }
        try:
            items = await self.read()
            await asyncio.to_thread(self._save_snapshot, items)
            return {"ok": True, "items": items, "options": options}
        except Exception as exc:
            log.warning("Raumlisten lesen fehlgeschlagen: %s", exc)
            cached = await asyncio.to_thread(self._load_snapshot)
            return failure(exc, cached=bool(cached), items=cached, options=options)

    async def run(self, body: dict[str, Any]) -> dict[str, Any]:
        action = str(body.get("action") or "")
        try:
            if action not in self._actions:
                raise invalid("action", "unbekannte Aktion")
            sid, result = await self._actions[action](body)
            events.add(f"shortcut_{action}", id=sid, result=result)
            if action == "start":
                if _rejected(result):
                    return failure(RobotRejected("den Start", result["code"]), result=result)
            elif not shortcuts.result_ok(result):
                return failure(Problem("shortcut_unconfirmed", "Roboter hat die Änderung nicht bestätigt"), result=result)
            return {"ok": True, "result": result}
        except Exception as exc:
            log.warning("Raumlisten-Aktion %s fehlgeschlagen: %s", action, exc)
            return failure(exc)

    async def _start(self, body: dict[str, Any]) -> tuple[int, Any]:
        sid = shortcuts.check_id(body.get("id"))
        await self.dev.ensure_saved_map(await self._map_of(sid))
        return sid, await self.dev.send("action", shortcuts.start_params(self.dev.did, sid), timeout=20)

    async def _map_of(self, sid: int) -> int | None:
        """Karte der Raumliste; None, wenn sie keine nennt. Ohne Antwort zaehlt der letzte bekannte Stand."""
        try:
            items = await self._list()
        except Exception as exc:
            log.warning("Karte der Raumliste %s nicht gelesen: %s", sid, exc)
            items = await asyncio.to_thread(self._load_snapshot)
        return self._known_map(next((i for i in items if i.get("id") == sid), {}))

    @staticmethod
    def _known_map(item: dict) -> int | None:
        map_id = shortcuts.map_id_value(item.get("map_id"))
        return map_id if map_id > 0 else None

    def _new_map(self, wanted: Any) -> int | None:
        """Karte fuer eine neue Raumliste: die gewuenschte (muss in der Kartenliste stehen), sonst die des Roboters."""
        if wanted in (None, ""):
            return self.dev.saved_map_id()
        map_id = shortcuts.map_id_value(wanted)
        ids = {e["id"] for e in self.dev.maps.listing()[0]}
        if map_id <= 0 or (ids and map_id not in ids):
            raise Problem("unknown_map", f"Karte {wanted} steht nicht in der Kartenliste", id=wanted)
        return map_id

    async def _save(self, body: dict[str, Any]) -> tuple[int, Any]:
        tasks = shortcuts.rooms_from_ui(body.get("rooms"), mode_values=self.dev.profile.mode_values, wetness=self._wetness())
        name = shortcuts.clean_name(body.get("name"))
        if body.get("id") in (None, ""):
            map_id = self._new_map(body.get("map_id"))
            sid = shortcuts.next_id(i["id"] for i in await self.read())
            return sid, await self._call("EDIT_COMMAND", shortcuts.edit_create(sid, name, tasks, map_id))
        sid = shortcuts.check_id(body.get("id"))
        old = next((i for i in await self.read() if i["id"] == sid), None)
        if old is None:
            raise Problem("shortcut_gone", "Raumliste nicht mehr auf dem Roboter")
        if not old.get("editable"):
            raise Problem("shortcut_not_editable",
                          "Dieser Kurzbefehl enthält Zonen oder mehrere Durchgänge und wird nicht überschrieben")
        result = await self._call("EDIT_COMMAND", shortcuts.edit_tasks(sid, tasks, self._known_map(old) or self.dev.saved_map_id()))
        if shortcuts.result_ok(result) and old["name"] != name:
            result = await self._call("EDIT_COMMAND", shortcuts.edit_rename(sid, name))
        return sid, result

    async def _rename(self, body: dict[str, Any]) -> tuple[int, Any]:
        sid = shortcuts.check_id(body.get("id"))
        return sid, await self._call("EDIT_COMMAND", shortcuts.edit_rename(sid, body.get("name")))

    async def _delete(self, body: dict[str, Any]) -> tuple[int, Any]:
        sid = shortcuts.check_id(body.get("id"))
        return sid, await self._call("EDIT_COMMAND", shortcuts.edit_delete(sid))
