"""Mehrere gespeicherte Karten: Jede Ansicht, Aktion und lokale Datei gehoert zu genau einer Karte."""
import asyncio
import base64
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest import mock

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import obstacles
from robot_actions import CURRENT_MAP_ONLY, RoomActions, ShortcutActions
import shortcuts as sc
from test_map_layer import Base, frame
from web import Web


def b64(text):
    return base64.b64encode(text.encode()).decode()


INFO = {
    15: {"seg_inf": {"1": {"name": b64("Bad"), "type": 1, "index": 4, "material": 5}}, "delsr": [2], "cleanareaorder": [{"1": 1}]},
    26: {"seg_inf": {"1": {"name": b64("Büro"), "type": 2, "index": 7, "material": 1}}},
}
CLEANSET = {"1": [1, 16, 1, 1, 2, 34]}


class TwoMaps(Base):
    """Karte 15 (EG) ist aktiv, 26 (OG) nur gespeichert. Das ``id`` der Eintraege ist nur ein Index."""

    def setUp(self):
        super().setUp()
        self.root.mkdir(parents=True)
        self.now = time.time()
        self.dev.send = mock.AsyncMock(return_value={"code": 0})
        self.write()
        self.maps = Web(self.dev, data_dir=self.data).robot().maps

    def write(self, curr=15, ids=(15, 26), age=60):
        names = {15: "EG", 26: "OG"}
        data = {"mapstr": [{"id": n, "name": names[i], "angle": str(90 * n), "map": frame(i, w=4 + n, info=INFO[i])}
                           for n, i in enumerate(ids)]}
        if curr is not None:
            data["curr_id"] = curr
        self.put("9", json.dumps(data), age)

    def put(self, slot, text, age=0):
        (self.root / slot).write_text(text)
        os.utime(self.root / slot, (self.now - age, self.now - age))


class StoreTests(TwoMaps):
    def test_every_listed_map_is_available(self):
        store = self.dev.maps
        self.assertEqual([store.saved(i).map_id for i in (15, 26)], [15, 26])
        self.assertIs(store.saved(26), store.saved(26))
        self.assertIsNone(store.saved(30))
        self.assertEqual((store.active().map_id, store.current_id()), (15, 15))

    def test_current_map_may_be_missing_or_unlisted(self):
        for age, (curr, active, current) in enumerate(((None, 15, 15), (26, 26, 26), (30, 15, 30))):
            with self.subTest(curr=curr):
                self.write(curr=curr, age=age)
                self.assertEqual((self.dev.maps.active().map_id, self.dev.maps.current_id()), (active, current))
                self.assertEqual(self.dev.maps.saved(26).map_id, 26)

    def test_change_is_noticed(self):
        self.dev.maps.saved(26)
        self.write(ids=(15,), age=10)
        self.assertIsNone(self.dev.maps.saved(26))


class ViewTests(TwoMaps):
    def test_view_belongs_to_the_requested_map(self):
        self.dev.map_path = "S10,10L50,0"
        self.put("0", frame(1, info={"curid": "15", "cleanset": CLEANSET, "ai_obstacle": [[1, 2, 130, 0.9]]}))
        self.dev.props["6.1"] = frame(1, "P", x=50, y=50)
        got = {i: self.maps.rooms_view("auto", i) for i in (None, 15, 26)}
        self.assertEqual({i: (v["map_id"], v["map_name"], v["map_angle"], v["width"], v["active"], v["rooms"][0]["name"])
                          for i, v in got.items()},
                         {None: (15, "EG", 0, 4, True, "Bad"), 15: (15, "EG", 0, 4, True, "Bad"),
                          26: (26, "OG", 90, 5, False, "Büro")})
        for i in (None, 15):
            self.assertTrue(got[i]["robot"] and got[i]["path"] and got[i]["markers"]["obstacles"])
            self.assertEqual(got[i]["rooms"][0]["attrs"]["cleanset"], CLEANSET["1"])
        self.assertEqual((got[26]["robot"], got[26]["path"], got[26]["markers"]["obstacles"]), (None, [], []))
        self.assertNotIn("cleanset", got[26]["rooms"][0]["attrs"])
        self.assertEqual({k: self.maps.robot_view("saved", 26)[k] for k in ("map_id", "robot", "path")},
                         {"map_id": 26, "robot": None, "path": []})
        self.assertNotEqual(self.maps.png("saved", map_id=15), self.maps.png("saved", map_id=26))

    def test_no_saved_map_is_active_on_an_unsaved_floor(self):
        self.write(curr=30)
        self.put("0", frame(1, info={"curid": 30}))
        self.assertEqual([self.maps.rooms_view("saved", i)["active"] for i in (None, 15, 26)], [False] * 3)
        live = self.maps.rooms_view("auto")
        self.assertEqual((live["view"], live["active"], live["maps"]["current"]), ("live", True, 30))
        self.assertEqual(self.maps.rooms_view("auto", 26)["view"], "saved")

    def test_unknown_map(self):
        self.assertEqual(self.maps.rooms_view("saved", 99)["code"], "unknown_map")
        self.assertEqual(self.maps.robot_view("saved", 99)["code"], "unknown_map")
        self.assertIsNone(self.maps.png("saved", map_id=99))
        (self.root / "9").unlink()
        self.assertEqual(self.maps.rooms_view("saved", 15)["code"], "no_map")

    def test_http_parameter(self):
        async def run():
            async with TestClient(TestServer(Web(self.dev, data_dir=self.data).app)) as client:
                async def rooms(query):
                    data = await (await client.get("/api/rooms" + query)).json()
                    return data.get("map_id") or data["code"]
                self.assertEqual([await rooms(q) for q in ("", "?map=", "?map=26", "?view=saved&map=15", "?map=99", "?map=x")],
                                 [15, 15, 26, 15, "unknown_map", "unknown_map"])
                self.assertEqual([(await client.get(f"/api/map.png?view=saved&map={i}")).status for i in (26, 99, "x")], [200, 404, 404])
                data = await (await client.get("/api/shortcuts")).json()
                self.assertEqual({i: r[0]["name"] for i, r in data["rooms_by_map"].items()}, {"15": "Bad", "26": "Büro"})
                self.assertEqual((data["rooms"][0]["name"], data["maps"]["ids"], data["maps"]["current"]), ("Bad", [15, 26], 15))
        asyncio.run(run())


class ActionTests(TwoMaps):
    def setUp(self):
        super().setUp()
        self.dev.ensure_saved_map = mock.AsyncMock()
        self.rooms = RoomActions(self.dev, self.maps)
        self.put("0", frame(1, info={"curid": 15, "cleanset": CLEANSET}))

    def run_action(self, **body):
        self.dev.send.reset_mock()
        return asyncio.run(self.rooms.run(body))

    def payload(self):
        return json.loads(self.dev.send.await_args.args[1]["in"][0]["value"])

    def test_edits_use_the_addressed_map(self):
        for body, payload in (
            ({"action": "rename_map", "name": "Oben"}, {"nrism": {"26": {"name": "Oben"}}}),
            ({"action": "rotate_map", "angle": 90}, {"smra": {"26": {"ra": 90}}}),
            ({"action": "rename", "id": 1, "name": "Neu"}, {"nsr": {"1": {"name": b64("Neu"), "type": 0, "index": 0}}, "mapid": 26}),
            # Name, Index und bisherige Bodenart kommen aus seg_inf von Karte 26
            ({"action": "set_room_type", "id": 1, "type": 4}, {"nsr": {"1": {"name": b64("Büro"), "type": 4, "index": 7}}, "mapid": 26}),
            ({"action": "set_floor", "id": 1, "material": 7}, {"nsm": {"1": {"material": 7}}, "mapid": 26}),
            ({"action": "merge", "ids": [1, 2]}, {"msr": [1, 2], "mapid": 26}),
            ({"action": "split", "id": 1, "line": [1, 2, 3, 4]}, {"dsrid": [1, 2, 3, 4, 1], "mapid": 26}),
            ({"action": "select_map"}, {"sm": {}, "mapid": 26}),
            ({"action": "backup_map"}, 26),
        ):
            with self.subTest(action=body["action"]):
                self.assertTrue(self.run_action(**body, map_id=26)["ok"])
                self.assertEqual(self.payload(), payload)
        self.run_action(action="set_floor", id=1, material=7, map_id=15)  # dort war es Teppich 5
        self.assertEqual(self.payload(), {"nsm": {"1": {"material": 6}}, "carpetmaterial": {"roomcpt": [[1, 7]]}, "mapid": 15})

    def test_commands_without_map_id_need_the_current_map(self):
        bodies = {
            "hide_room": {"id": 1, "hidden": True}, "zones": {}, "set_order": {"ids": [1]}, "clean": {"ids": [1]},
            "set_cleanset": {"rooms": {"1": {"times": 2}}}, "zone_clean": {"areas": [[1, 2, 3, 4]]},
        }
        self.assertEqual(set(bodies), CURRENT_MAP_ONLY)
        for action, body in bodies.items():
            with self.subTest(action=action):
                self.assertEqual(self.run_action(action=action, map_id=26, **body)["code"], "map_not_active")
                self.dev.send.assert_not_awaited()
                self.dev.ensure_saved_map.assert_not_awaited()
        for action, body in bodies.items():
            for extra in ({"map_id": 15}, {}):
                with self.subTest(action=action, **extra):
                    self.assertTrue(self.run_action(action=action, **body, **extra)["ok"])
                    self.dev.send.assert_awaited_once()

    def test_unknown_map_sends_nothing(self):
        for action in ("rename_map", "select_map", "clean", "backup_map"):
            self.assertEqual(self.run_action(action=action, map_id=99, name="x", ids=[1])["code"], "unknown_map")
            self.dev.send.assert_not_awaited()
        # save_map darf die neue, noch ungespeicherte Karte nennen
        self.assertTrue(self.run_action(action="save_map", map_id=99)["ok"])
        self.assertEqual(self.payload(), {"hsm": {}, "mapid": 99})


class RoomNameTests(TwoMaps):
    def names(self):
        return {i: self.maps.room_names_view(i)[0]["name"] for i in (15, 26)}

    def legacy(self):
        (self.data / "room_names.json").write_text(json.dumps({"1": "Alt"}))

    def test_name_counts_only_for_its_map_until_the_next_upload(self):
        self.maps.save_room_name(26, 1, "Studio")
        self.assertEqual(self.names(), {15: "Bad", 26: "Studio"})
        self.write(age=-60)  # der Roboter hat die Karte neu hochgeladen
        self.assertEqual(self.names(), {15: "Bad", 26: "Büro"})

    def test_name_stays_while_the_robot_has_none(self):
        self.maps.save_room_name(26, 1, "Studio")
        with mock.patch.dict(INFO, {26: {}}):
            self.write(age=-60)
        self.assertEqual(self.names(), {15: "Bad", 26: "Studio"})

    def test_legacy_file_moves_to_the_only_map(self):
        self.write(ids=(15,))
        self.legacy()
        self.assertEqual(self.maps.room_names_view()[0]["name"], "Alt")
        self.write()
        self.assertEqual(self.names(), {15: "Alt", 26: "Büro"})

    def test_legacy_file_is_dropped_with_several_maps(self):
        self.legacy()
        self.assertEqual(self.names(), {15: "Bad", 26: "Büro"})
        self.write(ids=(26,), curr=26)
        self.assertEqual(self.maps.room_names_view()[0]["name"], "Büro")


class CleansetTests(TwoMaps):
    def test_frame_must_belong_to_the_map(self):
        other = {"1": [3, 16, 1, 1, 2, 34]}
        self.put("0", frame(1, info={"curid": "26", "cleanset": other}))
        self.assertIsNone(self.maps.cleanset())
        self.put("1", frame(1, info={"curid": 15, "cleanset": CLEANSET}), age=30)
        self.assertEqual((self.maps.cleanset(), self.maps.cleanset(26)), (CLEANSET, other))
        self.put("0", frame(1, info={"cleanset": other}))  # ohne curid: Karte des Roboters
        self.assertEqual((self.maps.cleanset(), self.maps.cleanset(26)), (other, None))

    def test_edits_are_kept_per_map(self):
        self.put("0", frame(1, info={"curid": 15, "cleanset": CLEANSET}), age=30)
        self.put("1", frame(1, info={"curid": 26, "cleanset": CLEANSET}), age=30)
        self.maps.edits.remember(self.maps.cleanset_key(26), {"1": {"suction": 3}})
        self.assertEqual((self.maps.cleanset()["1"][0], self.maps.cleanset(26)["1"][0]), (1, 3))


class ObstacleTests(TwoMaps):
    A, B = [[1, 2, 130, 0.9]], [[3, 4, 131, 0.8]]

    def test_live_frame_is_stored_under_curid(self):
        obstacles.remember_from_text(self.data, frame(1, info={"curid": "15", "ai_obstacle": self.A}))
        obstacles.remember_from_text(self.data, frame(2, info={"curid": 26, "ai_obstacle": self.B}))
        self.assertEqual([obstacles.load(self.data, i)["ai_obstacle"] for i in (15, 26)], [self.A, self.B])
        self.assertIsNone(obstacles.load(self.data, 1))

    def test_legacy_file_and_limit(self):
        (self.data / "obstacles.json").write_text(json.dumps({"map_id": 15, "saved_at": 5, "ai_obstacle": self.A}))
        obstacles.save(self.data, 26, self.B)
        self.assertEqual([obstacles.load(self.data, i)["ai_obstacle"] for i in (15, 26)], [self.A, self.B])
        for i in range(100, 100 + obstacles.KEEP):
            obstacles.save(self.data, i, self.A, now=i)
        self.assertEqual(len(json.loads((self.data / "obstacles.json").read_text())["maps"]), obstacles.KEEP)

    def test_markers_ignore_frames_of_other_maps(self):
        self.put("0", frame(1, info={"curid": 26, "ai_obstacle": self.B}))
        self.assertEqual(self.maps.marker_info({}, 15), ({}, None))
        self.put("1", frame(1, info={"curid": 15, "ai_obstacle": self.A}), age=30)
        self.assertEqual(self.maps.marker_info({}, 15), ({"ai_obstacle": self.A}, "frame_1"))

    def test_live_property_counts_by_curid(self):
        self.dev.props["6.1"] = frame(1, info={"curid": 26, "ai_obstacle": self.B})
        self.assertEqual(self.maps.marker_info({}, 15), ({}, None))
        self.assertEqual(self.maps.marker_info({}, 26)[1], "live")


class ShortcutTests(TwoMaps):
    ROOMS = [{"id": 1, "suction": "standard", "water": "medium", "times": 1, "mode": "sweeping"}]

    def setUp(self):
        super().setUp()
        self.listed = [{"id": 32, "name": b64("Oben"), "mapId": 26}, {"id": 33, "name": b64("Ohne"), "mapId": -1}]
        self.edits = []
        self.dev.send = mock.AsyncMock(side_effect=self.robot)
        self.dev.raw_action = mock.AsyncMock(return_value={"code": 0})
        self.sc = ShortcutActions(self.dev, self.data)

    async def robot(self, _method, params, **_):
        value = params["in"][-1]["value"]
        if params["aiid"] == 1:
            return {"code": 0}
        call = json.loads(value)
        if call["cmd"] == "EDIT_COMMAND":
            self.edits.append(call["params"])
        answer = {"GET_COMMANDS": json.dumps(self.listed), "GET_COMMAND_BY_ID": "[[[1,1,16,1,2,1]]]"}.get(call["cmd"], "0")
        return {"code": 0, "out": [{"piid": 10, "value": answer}]}

    def run_action(self, **body):
        self.edits.clear()
        with mock.patch("device.asyncio.sleep", mock.AsyncMock()):
            return asyncio.run(self.sc.run(body))

    def save(self, **body):
        result = self.run_action(action="save", name="Oben", rooms=self.ROOMS, **body)
        return self.edits[0]["mapId"] if result["ok"] else result["code"]

    def selected(self, sid):
        self.dev.raw_action.reset_mock()
        self.assertTrue(self.run_action(action="start", id=sid)["ok"])
        return json.loads(self.dev.raw_action.await_args.args[2][0]["value"])

    def test_list_reads_map_id(self):
        self.assertEqual([i["map_id"] for i in sc.parse_list([{"id": 32, "mapId": "26"}, {"id": 33, "mapId": -1}])], [26, -1])

    def test_edit_keeps_the_map(self):
        self.assertEqual((self.save(id=32), self.save(id=33)), (26, 15))

    def test_create_for_a_map(self):
        self.assertEqual((self.save(), self.save(map_id=26), self.save(map_id=99)), (15, 26, "unknown_map"))
        self.assertEqual(self.edits, [])

    def test_start_selects_the_map_of_the_shortcut(self):
        self.assertEqual((self.selected(32), self.selected(33)), ({"sm": {}, "mapid": 26}, {"sm": {}, "mapid": 15}))

    def test_start_uses_the_last_known_list_without_answer(self):
        asyncio.run(self.sc.overview())
        robot = self.robot

        async def silent(method, params, **more):
            if params["aiid"] == 8:
                raise TimeoutError("weg")
            return await robot(method, params, **more)
        self.dev.send.side_effect = silent
        self.assertEqual(self.selected(32)["mapid"], 26)


if __name__ == "__main__":
    unittest.main()
