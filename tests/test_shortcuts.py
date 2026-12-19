"""Kurzbefehle (Raumlisten): Nutzlasten und Umrechnung ohne Roboter und ohne aiohttp."""
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"
sys.path.insert(0, str(APP))

import shortcuts as sc  # noqa: E402

MODES = {"SWEEPING_AND_MOPPING": 0, "MOPPING": 1, "SWEEPING": 2, "MOPPING_AFTER_SWEEPING": 3}
WET = {"low": 5, "medium": 16, "high": 27}


class ProtocolTests(unittest.TestCase):
    def test_action_params(self):
        p = sc.action_params("123", "GET_COMMAND_BY_ID", {"id": 33})
        self.assertEqual((p["siid"], p["aiid"]), (4, 8))
        self.assertEqual(p["in"][0]["piid"], 10)
        self.assertEqual(json.loads(p["in"][0]["value"]), {"cmd": "GET_COMMAND_BY_ID", "params": {"id": 33}})
        self.assertNotIn(" ", p["in"][0]["value"])

    def test_start_params_like_tasshack(self):
        p = sc.start_params("1", 33)
        self.assertEqual((p["siid"], p["aiid"]), (4, 1))
        self.assertEqual(p["in"], [{"piid": 1, "value": 25}, {"piid": 10, "value": "33"}])

    def test_list_parse(self):
        raw = json.dumps([{"id": 40, "name": sc.encode_name("Küche")}, {"id": 32, "name": sc.encode_name("Bad"), "state": "1"}])
        items = sc.parse_list(raw)
        self.assertEqual([i["id"] for i in items], [32, 40])
        self.assertEqual(items[1]["name"], "Küche")
        self.assertTrue(items[0]["running"])
        self.assertEqual(sc.parse_list(""), [])
        self.assertEqual(sc.parse_list("kein json"), [])
        self.assertEqual(sc.parse_list({"a": 1}), [])

    def test_out_value_and_result(self):
        ok = {"code": 0, "out": [{"piid": 10, "value": "0"}]}
        self.assertTrue(sc.result_ok(ok))
        self.assertTrue(sc.result_ok({"result": ok}))
        self.assertFalse(sc.result_ok({"code": 0, "out": [{"value": "1"}]}))
        self.assertFalse(sc.result_ok({"code": -1, "out": [{"value": "0"}]}))
        self.assertFalse(sc.result_ok({"code": 0}))
        self.assertFalse(sc.result_ok(None))

    def test_edit_payloads(self):
        tasks = [[[3, 1, 16, 1, 2, 1]]]
        c = sc.edit_create(33, "Küche", tasks, 15)
        self.assertEqual(c, {"id": 33, "name": sc.encode_name("Küche"), "tasks": tasks, "type": 1, "mapId": 15})
        self.assertEqual(sc.edit_create(33, "x", tasks, None)["mapId"], -1)
        self.assertEqual(sc.edit_tasks(33, tasks, 15), {"id": 33, "tasks": tasks, "type": 2, "mapId": 15})
        self.assertEqual(sc.edit_rename(33, "Bad"), {"id": 33, "name": sc.encode_name("Bad"), "type": 3})
        self.assertEqual(sc.edit_delete(33), {"id": 33, "type": 4})

    def test_validation(self):
        for bad in ("", "  ", "x" * 21):
            with self.assertRaises(ValueError):
                sc.clean_name(bad)
        for bad in (24, 129, "x", None, True):
            with self.assertRaises(ValueError):
                sc.check_id(bad)
        self.assertEqual(sc.check_id("32"), 32)

    def test_next_id(self):
        self.assertEqual(sc.next_id([]), 32)
        self.assertEqual(sc.next_id([32, 33, 35]), 34)
        with self.assertRaises(ValueError):
            sc.next_id(range(32, 129))


class RoomTests(unittest.TestCase):
    def room(self, **kw):
        base = {"id": 3, "suction": "standard", "water": "medium", "times": 1, "mode": "sweeping"}
        base.update(kw)
        return base

    def test_wetness_item_matches_plugin_shape(self):
        tasks = sc.rooms_from_ui([self.room(), self.room(id=5, suction="turbo", water="high", times=2, mode="mopping_after_sweeping")],
                                 mode_values=MODES, wetness=WET)
        self.assertEqual(tasks, [[[3, 1, 16, 1, 2, 1], [5, 3, 27, 2, 3, 1]]])

    def test_non_wetness_water_is_level_plus_one(self):
        tasks = sc.rooms_from_ui([self.room(water="low"), self.room(id=4, water="high")], mode_values=MODES, wetness=None)
        self.assertEqual([i[2] for i in tasks[0]], [2, 4])

    def test_rejects_bad_input(self):
        cases = [
            [],
            [self.room(suction="x")],
            [self.room(mode="x")],
            [self.room(water="x")],
            [self.room(times=0)],
            [self.room(times=4)],
            [self.room(id=0)],
            [self.room(), self.room()],
            "kein Liste",
        ]
        for rooms in cases:
            with self.assertRaises(ValueError, msg=rooms):
                sc.rooms_from_ui(rooms, mode_values=MODES, wetness=WET)

    def test_extra_values_are_kept(self):
        tasks = sc.rooms_from_ui([self.room(extra=[33])], mode_values=MODES, wetness=WET)
        self.assertEqual(tasks, [[[3, 1, 16, 1, 2, 33]]])

    def test_read_back(self):
        parsed = sc.parse_tasks(json.dumps([[[3, 1, 16, 1, 2, 1], [5, 3, 27, 2, 3, 1]]]))
        view = sc.tasks_to_rooms(parsed)
        self.assertTrue(view["editable"])
        ui = sc.rooms_to_ui(view, mode_values=MODES, wetness=WET)
        self.assertEqual(ui[0], {"id": 3, "suction": "standard", "water": "medium", "times": 1, "mode": "sweeping", "extra": [1]})
        self.assertEqual(ui[1]["mode"], "mopping_after_sweeping")
        self.assertEqual(ui[1]["water"], "high")

    def test_zone_whole_house_and_stages_are_not_editable(self):
        for raw in ([[[-1, 1, 3, 1, 2]]], [[[3, 1, 16, 1, 2, 1]], [[3, 1, 16, 1, 1, 1]]], [[[-2, 1, 3, 1, 2, 0, 0, 10, 10, 0]]]):
            view = sc.tasks_to_rooms(sc.parse_tasks(json.dumps(raw)))
            self.assertFalse(view["editable"], raw)

    def test_parse_tasks_rejects_garbage(self):
        self.assertEqual(sc.parse_tasks("x"), [])
        self.assertEqual(sc.parse_tasks('[[1]]'), [])
        self.assertEqual(sc.parse_tasks('{"a":1}'), [])


class WebSourceTests(unittest.TestCase):
    SRC = (APP / "web.py").read_text()

    def test_routes_and_nav(self):
        for needle in ('web.get("/shortcuts"', 'web.get("/api/shortcuts"', 'web.post("/api/shortcuts/action"',
                       'href="shortcuts"@@CUR_SHORTCUTS@@', "SHORTCUTS_PAGE ="):
            self.assertIn(needle, self.SRC)

    def test_page_uses_relative_urls(self):
        self.assertIn("j('api/shortcuts')", self.SRC)
        self.assertIn("j('api/shortcuts/action'", self.SRC)

    def test_only_documented_commands(self):
        for cmd in ("GET_COMMANDS", "GET_COMMAND_BY_ID", "EDIT_COMMAND"):
            self.assertIn(f'"{cmd}"', self.SRC)


if __name__ == "__main__":
    unittest.main()
