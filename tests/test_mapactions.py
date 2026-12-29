import json, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapactions as ma  # noqa: E402


class HideTest(unittest.TestCase):
    def test_payload(self):
        self.assertEqual(ma.build_map_payload("hide_rooms", ids=[3, 5]), {"delsr": [3, 5]})

    def test_empty_list_shows_all(self):
        self.assertEqual(ma.build_map_payload("hide_rooms", ids=[]), {"delsr": []})

    def test_add(self):
        self.assertEqual(ma.update_hidden([3], 5, True), [3, 5])

    def test_add_duplicate(self):
        self.assertEqual(ma.update_hidden([3, 5], 5, True), [3, 5])

    def test_remove(self):
        self.assertEqual(ma.update_hidden([3, 5], 3, False), [5])

    def test_remove_last_gives_empty(self):
        self.assertEqual(ma.update_hidden([3], 3, False), [])

    def test_remove_missing(self):
        self.assertEqual(ma.update_hidden([3], 9, False), [3])

    def test_dedupe_and_strings(self):
        self.assertEqual(ma.update_hidden(["3", 3, 4], "5", True), [3, 4, 5])

    def test_invalid_ids(self):
        for bad in (0, -1, "x", None, True):
            with self.assertRaises(ValueError):
                ma.update_hidden([], bad, True)
        with self.assertRaises(ValueError):
            ma.build_map_payload("hide_rooms", ids=[1, "a"])

    def test_hidden_rooms_from_info(self):
        self.assertEqual(ma.hidden_rooms({"delsr": [2, 4, 2]}), [2, 4])
        self.assertEqual(ma.hidden_rooms({}), [])
        self.assertEqual(ma.hidden_rooms(None), [])
        self.assertEqual(ma.hidden_rooms({"delsr": "x"}), [])
        self.assertEqual(ma.hidden_rooms({"delsr": [1, "a"]}), [])


class MapPayloadTest(unittest.TestCase):
    def test_select_save(self):
        self.assertEqual(ma.build_map_payload("select_map", map_id=7), {"sm": {}, "mapid": 7})
        self.assertEqual(ma.build_map_payload("save_map", map_id=7), {"hsm": {}, "mapid": 7})

    def test_delete(self):
        self.assertEqual(ma.build_map_payload("delete_map", map_id=7), {"cm": {}, "mapid": 7})
        self.assertEqual(ma.build_map_payload("delete_map"), {"cm": {}})

    def test_rename(self):
        self.assertEqual(ma.build_map_payload("rename_map", map_id=7, name=" Haus "),
                         {"nrism": {"7": {"name": "Haus"}}})
        for bad in ("", "  ", None):
            with self.assertRaises(ValueError):
                ma.build_map_payload("rename_map", map_id=7, name=bad)

    def test_rotate(self):
        for a in (0, 90, 180, 270):
            self.assertEqual(ma.build_map_payload("rotate_map", map_id=7, angle=a), {"smra": {"7": {"ra": a}}})
        for bad in (45, 360, -90, "x", None):
            with self.assertRaises(ValueError):
                ma.build_map_payload("rotate_map", map_id=7, angle=bad)

    def test_merge_split(self):
        self.assertEqual(ma.build_map_payload("merge", ids=[1, 2], map_id=7), {"msr": [1, 2], "mapid": 7})
        with self.assertRaises(ValueError):
            ma.build_map_payload("merge", ids=[1, 1], map_id=7)
        self.assertEqual(ma.build_map_payload("split", id=3, line=[1.4, 2, 3, 4.6], map_id=7),
                         {"dsrid": [1, 2, 3, 5, 3], "mapid": 7})
        with self.assertRaises(ValueError):
            ma.build_map_payload("split", id=3, line=[1, 2], map_id=7)

    def test_invalid_map_id_and_action(self):
        for bad in (None, 0, "x", True):
            with self.assertRaises(ValueError):
                ma.build_map_payload("select_map", map_id=bad)
        with self.assertRaises(ValueError):
            ma.build_map_payload("nope")

    def test_action_params(self):
        p = ma.to_action_params("D1", {"delsr": [3]})
        self.assertEqual((p["siid"], p["aiid"], p["in"][0]["piid"]), (6, 2, 4))
        self.assertEqual(p["in"][0]["value"], '{"delsr":[3]}')
        self.assertEqual(json.loads(p["in"][0]["value"]), {"delsr": [3]})



class ResultTest(unittest.TestCase):
    def ok(self, v):
        return {"did": "D", "siid": 6, "aiid": 2, "out": [{"piid": 6, "value": v}], "code": 0}

    def test_codes(self):
        self.assertEqual(ma.result_code(self.ok(0)), 0)
        self.assertEqual(ma.result_code(self.ok(1)), 1)
        self.assertIsNone(ma.result_code({"code": 0}))
        self.assertIsNone(ma.result_code(None))
        self.assertIsNone(ma.result_code({"out": [{"piid": 6, "value": "x"}]}))

    def test_rejection(self):
        self.assertIsNone(ma.rejection_message(self.ok(0)))
        self.assertIsNone(ma.rejection_message({"code": 0}))
        self.assertIn("abgelehnt", ma.rejection_message(self.ok(1)))
        self.assertIn("15", ma.rejection_message(self.ok(15)))



class SavedMapsTest(unittest.TestCase):
    @staticmethod
    def frame(map_id):
        import base64, zlib
        raw = map_id.to_bytes(2, "little") + bytes(30)
        return base64.b64encode(zlib.compress(raw)).decode().replace("/", "_").replace("+", "-")

    def test_ids_and_current(self):
        text = json.dumps({"curr_id": 15, "mapstr": [{"map": self.frame(15)}, {"map": self.frame(7)}, {"map": self.frame(7)}]})
        self.assertEqual(ma.saved_maps(text), ([15, 7], 15))

    def test_broken_input(self):
        for bad in ("", "{", "[]", '{"mapstr":"x"}', '{"mapstr":[null,{"map":"?"}]}'):
            self.assertEqual(ma.saved_maps(bad)[0], [])
        self.assertEqual(ma.saved_maps('{"curr_id":"x"}'), ([], None))

    def test_current_is_saved(self):
        listed = json.dumps({"curr_id": 15, "mapstr": [{"map": self.frame(15)}]})
        unsaved = json.dumps({"curr_id": 42, "mapstr": [{"map": self.frame(15)}]})
        self.assertTrue(ma.current_is_saved(listed))
        self.assertFalse(ma.current_is_saved(unsaved))
        # ohne lesbare Liste oder curr_id aendert sich nichts
        for text in ("", "{", '{"curr_id":42}', json.dumps({"mapstr": [{"map": self.frame(15)}]})):
            self.assertTrue(ma.current_is_saved(text))



class FloorTest(unittest.TestCase):
    def test_payload(self):
        self.assertEqual(ma.build_map_payload("set_floor", id=3, material=1, direction=1, map_id=7),
                         {"nsm": {"3": {"material": 1, "direction": 1}}, "mapid": 7})
        self.assertEqual(ma.build_map_payload("set_floor", id="3", material="2", direction="0", map_id=7)["nsm"]["3"],
                         {"material": 2, "direction": 0})

    def test_invalid(self):
        for kw in ({"material": 3, "direction": 0}, {"material": 4, "direction": 0},
                   {"material": 1, "direction": 2}, {"material": "x", "direction": 0},
                   {"material": None, "direction": 0}):
            with self.assertRaises(ValueError):
                ma.build_map_payload("set_floor", id=3, map_id=7, **kw)
        with self.assertRaises(ValueError):
            ma.build_map_payload("set_floor", id=0, material=1, direction=0, map_id=7)



class SavedMapInfosTest(unittest.TestCase):
    def test_name_and_angle(self):
        f = SavedMapsTest.frame
        text = json.dumps({"mapstr": [
            {"id": 0, "name": "", "angle": "270", "map": f(15)},
            {"id": 1, "name": "OG", "angle": 90, "map": f(7)},
            {"id": 2, "angle": "45", "map": f(9)},
            {"map": f(9)},
            None,
        ]})
        self.assertEqual(ma.saved_map_infos(text), [
            {"id": 15, "name": "", "angle": 270},
            {"id": 7, "name": "OG", "angle": 90},
            {"id": 9, "name": "", "angle": None},
        ])

    def test_broken(self):
        for bad in ("", "{", "[]", '{"mapstr":"x"}'):
            self.assertEqual(ma.saved_map_infos(bad), [])


if __name__ == "__main__":
    unittest.main()
