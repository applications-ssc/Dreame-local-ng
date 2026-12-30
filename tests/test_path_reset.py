"""Gesammelte Fahrspur: Start einer Reinigung oder Kartierung verwirft sie auf jedem Weg zum Roboter; Kartenpruefung."""
import asyncio
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from api import DreameApi
from test_map_layer import Base, frame
from web import Web

PATH = "S100,200L10,-50"


def custom(mode, piid=1):
    return {"siid": 4, "aiid": 1, "in": [{"piid": piid, "value": mode}]}


class PathResetTests(Base):
    def setUp(self):
        super().setUp()
        self.web = Web(self.dev, data_dir=self.data)
        self.api = DreameApi(self.dev, 0, "", "", self.data)

    def request(self, body):
        return SimpleNamespace(query={}, json=mock.AsyncMock(return_value=body), match_info={}, headers={})

    def path_after(self, call, sent=1):
        """Spur nach dem Aufruf; der simulierte Roboter bestaetigt sofort."""
        async def publish(_topic, _payload):
            for fut in self.dev._pending.values():
                asyncio.get_running_loop().call_soon(lambda f=fut: f.done() or f.set_result({"code": 0}))
            return sent
        self.dev.clear_map_path()
        self.dev.add_map_path(PATH)
        with mock.patch.object(self.dev, "_publish", publish):
            asyncio.run(call())
        return self.dev.map_path

    def test_every_entry_point_resets_on_mapping_and_start(self):
        for params in (custom(2), custom("21"), {"siid": 2, "aiid": 1}):
            with self.subTest(params=params):
                self.assertEqual(self.path_after(lambda p=params: self.web.command(
                    self.request({"method": "action", "params": p}))), "")
                self.assertEqual(self.path_after(lambda p=params: self.api.send_command(
                    self.request({"data": {"method": "action", "params": p, "id": 1}}))), "")
        self.assertEqual(self.path_after(lambda: self.dev.action("start")), "")
        self.assertEqual(self.path_after(lambda: self.web.room_action(self.request({"action": "fast_map"}))), "")

    def test_other_commands_keep_the_path(self):
        for params in (custom(18), custom(2, piid=10), {"siid": 2, "aiid": 2}, None):
            with self.subTest(params=params):
                self.assertEqual(self.path_after(lambda p=params: self.dev.send("action", p)), PATH)

    def test_unsent_start_keeps_the_path(self):
        self.assertEqual(self.path_after(lambda: self.web.command(
            self.request({"method": "action", "params": custom(21)})), sent=0), PATH)

    def test_clear_path_is_local(self):
        self.dev.add_map_path(PATH)
        with mock.patch.object(self.dev, "_publish", side_effect=AssertionError):
            asyncio.run(self.web.room_action(self.request({"action": "clear_path"})))
        self.assertEqual(self.dev.map_path, "")


class MapcheckTests(Base):
    def check(self, text):
        import mapcheck
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "0").write_text(text)
        return mapcheck.check(self.root, "0", PATH)

    def test_header_scalars_and_path(self):
        r = self.check(frame(24, x=-5, y=7, info={"curid": 24, "tr": "S1,1", "name": "x" * 41, "ris": 2, "l": [1]}))
        self.assertTrue(r["ok"])
        self.assertEqual((r["map_id"], r["header"]["robot_x"], r["header"]["robot_y"], r["header"]["grid"]), (24, -5, 7, 50))
        self.assertEqual(r["json_scalars"], {"curid": 24, "ris": 2})
        self.assertEqual(r["path_mm"], {"n": 2, "x": [100, 110], "y": [150, 200], "first": [100, 200], "last": [110, 150]})

    def test_no_map(self):
        self.assertIn("kein zlib-Header", self.check("AAAA")["error"])

    def test_map_list(self):
        """Slot 9 ist JSON mit einem Frame je Karte; Kennwerte stammen von der aktuellen Karte."""
        r = self.check(json.dumps({"mapstr": [
            {"id": 1, "name": "", "angle": "0", "map": frame(24)},
            {"id": 2, "name": "OG", "angle": "90", "map": frame(25, x=9, info={"ris": 2})}], "curr_id": 25}))
        self.assertTrue(r["ok"], r)
        self.assertNotIn("error", r)
        self.assertNotIn("embedded_key", r)
        self.assertEqual((r["map_id"], r["header"]["robot_x"], r["json_ris"], r["current_listed"]), (25, 9, 2, True))
        self.assertEqual([(m["ok"], m["map_id"], m["name"], m["angle"]) for m in r["maps"]],
                         [(True, 24, "", "0"), (True, 25, "OG", "90")])
        self.assertEqual(r["path_mm"]["n"], 2)

    def test_map_list_current_map_not_saved_yet(self):
        r = self.check(json.dumps({"mapstr": [{"map": frame(24)}], "curr_id": 42}))
        self.assertTrue(r["ok"])
        self.assertEqual((r["map_id"], r["current_listed"]), (24, False))

    def test_map_list_reports_broken_entries(self):
        r = self.check(json.dumps({"mapstr": [{"map": "AAAA"}, None, {"map": frame(24)}], "curr_id": 24}))
        self.assertFalse(r["ok"])
        self.assertEqual([m["ok"] for m in r["maps"]], [False, False, True])
        self.assertIn("Karte 1 von 3: kein zlib-Header", r["error"])
        self.assertIn("Karte 2 von 3: Eintrag ohne Kartendaten", r["error"])
        self.assertEqual(r["map_id"], 24)

    def test_json_without_maps(self):
        for text in ("{}", '{"mapstr":[]}', '{"mapstr":"x"}'):
            with self.subTest(text=text):
                r = self.check(text)
                self.assertFalse(r["ok"])
                self.assertIn("JSON ohne Karten", r["error"])
        self.assertFalse(self.check("{")["ok"])


if __name__ == "__main__":
    unittest.main()
