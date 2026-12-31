"""Aktionen der Oberflaeche: Nutzlast an den Roboter, Antwort und Fehler, ohne HTTP."""
import asyncio
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapmodel import MapModel
from robot_actions import RoomActions, ShortcutActions, command
from test_map_layer import Base, frame

INFO = {"seg_inf": {"1": {"name": "QmFk", "index": 2, "material": 1}}, "delsr": [3],
        "cleanareaorder": [{"1": 1}, {"2": 2}]}


class ActionTests(Base):
    def setUp(self):
        super().setUp()
        self.root.mkdir(parents=True)
        (self.root / "9").write_text(json.dumps({"mapstr": [{"map": frame(24, info=INFO)}, {"map": frame(7)}], "curr_id": 24}))
        (self.root / "0").write_text(frame(24, info={"cleanset": {"1": [1, 16, 1, 1, 2, 34]}}))
        self.dev.send = mock.AsyncMock(return_value={"code": 0})
        self.dev.ensure_saved_map = mock.AsyncMock()
        self.maps = MapModel(self.dev, self.data)
        self.rooms = RoomActions(self.dev, self.maps)

    def run_action(self, **body):
        self.dev.send.reset_mock()
        return asyncio.run(self.rooms.run(body))

    def sent(self):
        p = self.dev.send.await_args.args[1]
        return p["siid"], p["aiid"], {i["piid"]: i["value"] for i in p["in"]}

    def test_map_edits_send_exact_payload(self):
        bad = base64.b64encode("Küche".encode()).decode()
        for body, payload in (
            ({"action": "rename", "id": 1, "name": " Küche "}, {"nsr": {"1": {"name": bad, "type": 0, "index": 0}}, "mapid": 24}),
            ({"action": "hide_room", "id": 1, "hidden": True}, {"delsr": [3, 1]}),
            ({"action": "select_map", "map_id": 7}, {"sm": {}, "mapid": 7}),
            ({"action": "rename_map", "name": "EG"}, {"nrism": {"24": {"name": "EG"}}}),
            ({"action": "rotate_map", "angle": 90}, {"smra": {"24": {"ra": 90}}}),
            ({"action": "save_map"}, {"hsm": {}, "mapid": 24}),
            ({"action": "set_room_type", "id": 1, "type": 4}, {"nsr": {"1": {"name": "QmFk", "type": 4, "index": 2}}, "mapid": 24}),
            ({"action": "set_floor", "id": 1, "material": 1, "direction": 1}, {"nsm": {"1": {"material": 1, "direction": 1}}, "mapid": 24}),
            ({"action": "set_order", "ids": [2, 1]}, {"cleanareaorder": [{"2": 1}, {"1": 2}]}),
            ({"action": "set_cleanset", "rooms": {"1": {"times": 3}}}, {"customeClean": [[1, 1, 16, 3, 2, 34]]}),
            ({"action": "merge", "ids": [1, 2]}, {"msr": [1, 2], "mapid": 24}),
            ({"action": "split", "id": 1, "line": [1.4, 2, 3, 4]}, {"dsrid": [1, 2, 3, 4, 1], "mapid": 24}),
            ({"action": "zones", "walls": [[1, 2, 3, 4]], "zones": [[5, 6, 7, 8.6, 9]], "extras": {"nocpt": [1], "x": [2]}},
             {"vw": {"line": [[1, 2, 3, 4]], "rect": [[5, 6, 7, 9]], "mop": [], "nocpt": [1]}}),
        ):
            with self.subTest(action=body["action"]):
                self.assertEqual(self.run_action(**body), {"ok": True, "result": {"code": 0}})
                siid, aiid, values = self.sent()
                self.assertEqual((siid, aiid, json.loads(values[4])), (6, 2, payload))
                dry = self.run_action(**body, dry_run=True)
                self.assertEqual(json.loads(dry["params"]["in"][0]["value"]).keys(), payload.keys())
                self.dev.send.assert_not_awaited()

    def test_clean_uses_room_values_before_global_ones(self):
        self.dev.get = lambda name: {"SUCTION_LEVEL": 0, "WATER_VOLUME": 3}.get(name)
        self.run_action(action="clean", ids=[1, 2, 3], times={"2": 9},
                        params={"1": {"suction": 3, "wetness": 5}, "2": {"suction": "turbo", "water": "medium"}, "3": {"suction": None}})
        siid, aiid, values = self.sent()
        self.assertEqual((siid, aiid, values[1]), (4, 1, 18))
        self.assertEqual(json.loads(values[10]), {"selects": [[1, 1, 3, 1, 1], [2, 3, 3, 2, 1], [3, 1, 0, 3, 1]]})
        self.dev.ensure_saved_map.assert_awaited()

    def test_zone_clean_and_backup(self):
        self.run_action(action="zone_clean", areas=[[1, 2, 3, 4.6], [1, 2]])
        self.assertEqual(self.sent(), (4, 1, {1: 19, 10: '{"areas":[[1,2,3,5]]}'}))
        self.run_action(action="backup_map")
        self.assertEqual(self.sent(), (6, 3, {4: "24"}))

    def test_invalid_requests_send_nothing(self):
        for body in ({"action": "clean"}, {"action": "zone_clean", "areas": [[1]]}, {"action": "merge", "ids": [1]},
                     {"action": "split", "id": 1, "line": [1]}, {"action": "rename", "id": 1, "name": " "}, {"action": "x"}, {}):
            with self.subTest(body=body):
                self.assertFalse(self.run_action(**body)["ok"])
                self.dev.send.assert_not_awaited()

    def test_refused_rename_is_not_remembered(self):
        self.dev.send.return_value = {"code": -1}
        self.assertFalse(self.run_action(action="rename", id=1, name="Neu")["ok"])
        self.assertFalse((self.data / "room_names.json").exists())
        self.dev.send.return_value = {"code": 0}
        self.run_action(action="rename", id=1, name="Neu")
        names = json.loads((self.data / "room_names.json").read_text())
        self.assertEqual({m: {r: e["name"] for r, e in rooms.items()} for m, rooms in names.items()}, {"24": {"1": "Neu"}})

    def test_without_map(self):
        (self.root / "9").unlink()
        self.assertEqual(self.run_action(action="merge", ids=[1, 2]), {"ok": False, "error": "keine Karte geladen", "code": "no_map", "params": {}})
        self.assertTrue(self.run_action(action="request_map", frame="{}")["ok"])
        self.assertEqual(self.sent(), (6, 1, {2: "{}"}))

    def test_command_status(self):
        for body, answer, want in (({}, None, (False, 400)), ({"get": ["STATE"]}, [{"code": 0}, {"code": -4}], (False, 200)),
                                   ({"action": "locate"}, {"code": 0}, (True, 200)), ({"action": "gibtsnicht"}, None, (False, 500))):
            with self.subTest(body=body):
                self.dev.send.return_value = answer
                res, status = asyncio.run(command(self.dev, body))
                self.assertEqual((res["ok"], status), want)

    def test_shortcuts_fall_back_to_last_known_list(self):
        sc = ShortcutActions(self.dev, self.data)
        sc.read = mock.AsyncMock(return_value=[{"id": 32}])
        self.assertTrue(asyncio.run(sc.overview())["ok"])
        sc.read = mock.AsyncMock(side_effect=RuntimeError("weg"))
        out = asyncio.run(sc.overview())
        self.assertEqual((out["ok"], out["cached"], out["items"]), (False, True, [{"id": 32}]))


if __name__ == "__main__":
    unittest.main()
