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


class TaskTests(Base):
    """Die Spur gehoert zu einer Aufgabe, und Fahrten ohne Reinigung kommen aus den Positionen."""

    def status(self, *values):
        for value in values:
            asyncio.run(self.dev._handle_status(json.dumps({"id": 1, "data": {"method": "properties_changed", "params": [
                {"siid": 4, "piid": 7, "value": value}]}}).encode()))

    def drive(self, *points):
        for point in points:
            self.dev.add_map_path(None, point)

    def test_new_task_resets_however_it_was_started(self):
        for task in (1, 2, 3, 4, 5, 20, 22):
            with self.subTest(task=task):
                self.status(0)
                self.dev.add_map_path(PATH)
                self.status(task)
                self.assertEqual((self.dev.map_path, self.dev.path_for_display()), ("", ""))

    def test_pause_and_restart_of_the_server_keep_the_path(self):
        self.dev.add_map_path(PATH)
        self.status(3, 8, 3, 0)  # erster Wert nach dem Start des Servers: Aufgabe laeuft schon
        self.assertEqual(self.dev.map_path, PATH)

    def test_poll_answer_resets_too(self):
        self.status(0)
        self.dev.add_map_path(PATH)
        asyncio.run(self.dev._handle_recv(json.dumps({"id": 1, "data": {"id": 1, "result": [
            {"siid": 4, "piid": 7, "value": 3, "code": 0}]}}).encode()))
        self.assertEqual(self.dev.map_path, "")

    def test_drive_to_the_next_stroke_is_a_move(self):
        self.dev.add_map_path("S0,0L500,0", (500, 0))
        self.drive((500, 20), (500, 900))
        self.assertEqual(self.dev.path_for_display(), "S0,0L500,0T500,0l500,900")
        self.dev.add_map_path("W500,1500L100,0", (600, 1500))
        self.assertEqual(self.dev.map_path_full, "S0,0L500,0T500,0l500,900l600,1500W500,1500L100,0")
        self.assertEqual(self.dev.map_path, "S0,0L500,0W500,1500L100,0")  # HA bekommt nur die Daten des Roboters

    def test_continued_stroke_is_no_move(self):
        self.dev.add_map_path("S0,0", (0, 0))
        self.drive((300, 0))
        self.dev.add_map_path("L600,0", (600, 0))
        self.assertEqual(self.dev.path_for_display(), "S0,0L600,0")

    def test_way_home_survives_a_restart_and_late_strokes_continue(self):
        self.status(1)
        self.dev.add_map_path("W0,0L100,0", (100, 0))
        self.drive((400, 0))
        self.status(0)
        self.drive((700, 0))
        self.dev.save_map_path()
        full = "W0,0L100,0T100,0l400,0T400,0l700,0"
        self.assertEqual((self.data / "map_path_full.txt").read_text(), full)
        self.dev.add_map_path("L50,0", (150, 0))
        self.assertEqual(self.dev.map_path_full, full + "W100,0L50,0")

    def test_gaps_are_not_connected(self):
        self.drive((0, 0), (500, 0), (9000, 0), (9500, 0))
        self.assertEqual(self.dev.path_for_display(), "T0,0l500,0T9000,0l9500,0")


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
