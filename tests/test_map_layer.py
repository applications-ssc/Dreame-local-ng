"""Karten-Schicht: aktive Karte, Kartenwechsel, Fahrspur und Raumwerte (synthetische Daten)."""
import asyncio
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapactions
from cleanset import GRACE, CleansetEdits
from device import Device
from frames import live_map_blob
from mapblob import MapFrame
from mapview import PATH_LIMIT, path_points, trim_path
from test_broker import Client
import test_process
from web import Web

FRAME_CS = {"1": [1, 16, 1, 1, 2, 34], "2": [1, 16, 1, 2, 2, 34]}


def frame(map_id, kind="I", w=4, h=3, info=None, frame_id=1, x=0, y=0):
    raw = bytearray(27)
    raw[0:2] = map_id.to_bytes(2, "little")
    raw[2:4] = frame_id.to_bytes(2, "little")
    raw[4] = ord(kind)
    raw[5:7] = x.to_bytes(2, "little", signed=True)
    raw[7:9] = y.to_bytes(2, "little", signed=True)
    raw[17:19] = (50).to_bytes(2, "little")
    raw[19:21] = w.to_bytes(2, "little")
    raw[21:23] = h.to_bytes(2, "little")
    raw += bytes([1]) * (w * h) + json.dumps(info or {}).encode()
    return base64.b64encode(zlib.compress(bytes(raw))).decode()


def write_list(root, ids, curr=None, mtime=None):
    root.mkdir(parents=True, exist_ok=True)
    data = {"mapstr": [{"map": frame(i), "name": f"Karte {i}", "angle": "90"} for i in ids]}
    if curr is not None:
        data["curr_id"] = curr
    (root / "9").write_text(json.dumps(data))
    if mtime:
        os.utime(root / "9", (mtime, mtime))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.dev = Device("1", "u", "mova.vacuum.r9540h", "eu", mock.AsyncMock(return_value=1), data_dir=self.data)
        self.root = self.data / "uploads" / "ali_dreame" / "u" / "1"


class FrameTests(unittest.TestCase):
    def test_roundtrip_keeps_bytes(self):
        text = frame(7, "P", info={"tr": "S1,2"}, x=-5)
        self.assertEqual(MapFrame.parse(MapFrame.parse(text).encode()).raw, MapFrame.parse(text).raw)

    def test_unreadable_json_is_kept(self):
        raw = bytes(MapFrame.parse(frame(7, "P")).raw[:39]) + b"kein json"
        f = MapFrame(raw)
        self.assertIsNone(f.info)
        f.map_id = 24
        self.assertEqual(MapFrame.parse(f.encode()).raw[2:], raw[2:])

    def test_pixels_must_fit(self):
        with self.assertRaises(ValueError):
            MapFrame.parse(frame(7)).pixels = b"x"


class ActiveMapTests(Base):
    """B4: Web-UI, API und Kartenauswahl vor der Reinigung meinen dieselbe Karte."""

    def everyone(self):
        return {self.dev.saved_map_id(), self.dev.maps.active().map_id, Web(self.dev, data_dir=self.data).robot().maps.load()["map_id"],
                MapFrame.parse(asyncio.run(live_map_blob(self.dev))).map_id}

    def test_current_map_need_not_be_first(self):
        write_list(self.root, [24, 26, 27], curr=26)
        self.assertEqual(self.everyone(), {26})

    def test_without_usable_curr_id_first_map_counts(self):
        for curr in (None, 99, "x"):
            write_list(self.root, [24, 26], curr=curr)
            self.assertEqual(self.dev.maps.active().map_id, 24)

    def test_single_frame_only_wins_if_newer_and_same_map(self):
        now = time.time()
        for single, age, want in ((26, 5, "9.frame"), (26, -5, "9"), (24, 5, "9")):
            with self.subTest(single=single, age=age):
                write_list(self.root, [24, 26], curr=26, mtime=now)
                (self.root / "9.frame").write_text(frame(single))
                os.utime(self.root / "9.frame", (now + age, now + age))
                self.assertEqual(self.dev.maps.active().source, want)
                self.assertEqual(self.everyone(), {26})

    def test_only_single_frame(self):
        self.root.mkdir(parents=True)
        (self.root / "9.frame").write_text(frame(5))
        self.assertEqual(self.dev.maps.active().map_id, 5)

    def test_missing_or_broken_files(self):
        self.assertIsNone(self.dev.maps.active())
        self.root.mkdir(parents=True)
        (self.root / "9").write_text("kaputt")
        self.assertIsNone(self.dev.maps.active())
        self.assertEqual(self.dev.maps.listing(), ([], None))

    def test_reads_files_only_after_change(self):
        write_list(self.root, [24, 26], curr=24)
        self.dev.maps.active()
        with mock.patch.object(Path, "read_text", side_effect=AssertionError):
            self.assertEqual(self.dev.maps.active().map_id, 24)
        write_list(self.root, [24, 26, 27], curr=26)
        self.assertEqual(self.dev.maps.active().map_id, 26)


class MapChangeTests(test_process.AppProcess):
    """B5: Live-Frames tragen nach einem Kartenwechsel ohne Neustart die neue Karten-ID."""

    def test_forwarded_frames_follow_active_map(self):
        proc = self.start()
        root = Path(self.data_dir) / "uploads" / "ali_dreame" / "u" / "1"
        self.wait_ready(proc)

        async def run():
            async def forwarded(kind):
                robot.publish("/status/1/u/m/eu/", {"data": {"method": "properties_changed", "params": [
                    {"siid": 6, "piid": 1, "value": frame(5, kind, info={"tr": "L1,1"}, frame_id=9, x=70)}]}})
                while True:
                    topic, msg = await ha.message()
                    if topic.startswith("/status/"):
                        return MapFrame.parse(msg["data"]["params"][0]["value"])

            port = self.ports["BROKER_PORT"]
            robot, ha = await Client.open(port, "device_1"), await Client.open(port, "ha", ["/status/#"])
            self.assertEqual((await forwarded("P")).map_id, 5)  # noch keine Karte bekannt
            for curr in (24, 26, 24):
                write_list(root, [24, 26], curr=curr, mtime=time.time() + curr)
                p, i = await forwarded("P"), await forwarded("I")
                self.assertEqual((p.map_id, i.map_id), (curr, curr))
                for f in (p, i):
                    self.assertEqual((f._u16(2), f._u16(5)), (9, 70))  # Frame-ID und Position vom Roboter
                self.assertEqual((p.info, i.info["ris"], i.info["fsm"]), ({"tr": "L1,1"}, 2, 1))
            # neue, ungespeicherte Etage: Frames bleiben, wie sie sind
            write_list(root, [24, 26], curr=30, mtime=time.time() + 99)
            self.assertEqual([(await forwarded(k)).map_id for k in "PI"], [5, 5])
            while Client.instances:
                Client.instances.pop().w.transport.abort()

        asyncio.run(run())


class PathTests(Base):
    """B6: Eine gekuerzte Fahrspur bleibt an ihrem Ort."""

    def points(self, path):
        return path_points(path, [0, 0], 50, 100, limit=10**9)

    def test_trimmed_path_keeps_position(self):
        path = "S1000,-2000" + "L13,-7" * 3000 + "W5,5" + "L-3,11" * 5000
        short = trim_path(path)
        self.assertLessEqual(len(short), PATH_LIMIT)
        full, cut = self.points(path), self.points(short)
        self.assertEqual(cut, full[-len(cut):])
        self.assertTrue(short.startswith("W"))  # Typ des entfallenen Abschnitts bleibt

    def test_every_cut_position(self):
        path = "M10,20L1,1L-2,3l50,60L4,4S7,8L1,0L0,1"
        full = self.points(path)
        for keep in range(1, len(path)):
            cut = self.points(trim_path(path, limit=1, keep=keep))
            self.assertEqual(cut, full[len(full) - len(cut):], keep)

    def test_short_path_untouched(self):
        self.assertEqual(trim_path("S1,1L2,2"), "S1,1L2,2")

    def test_device_collects_and_persists(self):
        self.dev.add_map_path("S500,500")
        x = 500
        for i in range(6000):
            step = 10 + i % 7
            x += step
            self.dev.map_path = trim_path(self.dev.map_path + f"L{step},0")
        self.dev.add_map_path("L1,0")
        self.dev.add_map_path("L1,0")  # Wiederholung desselben Segments
        self.dev.add_map_path(None)
        self.assertEqual(self.points(self.dev.map_path)[-1], self.points(f"S{x + 1},500")[0])
        self.assertEqual((self.data / "map_path.txt").read_text(), self.dev.map_path)

    def test_full_path_keeps_more_than_the_ha_path(self):
        self.dev.add_map_path("S0,0")
        for i in range(12000):
            self.dev.add_map_path(f"L{i % 5 + 1},{i % 3}")
        full = self.points(self.dev.map_path_full)
        short = self.points(self.dev.map_path)
        self.assertLessEqual(len(self.dev.map_path), PATH_LIMIT)  # geht als tr an HA
        self.assertGreater(len(full), len(short))
        self.assertEqual(len(full), 12001)  # nichts abgeschnitten
        # die Datei wird angehaengt und ergibt nach einem Neustart dieselbe Spur
        self.assertEqual((self.data / "map_path_full.txt").read_text(), self.dev.map_path_full)

    def test_clear_drops_both_paths(self):
        self.dev.add_map_path("S1,1L2,2")
        self.dev.clear_map_path()
        self.assertEqual((self.dev.map_path, self.dev.map_path_full), ("", ""))
        self.assertFalse((self.data / "map_path_full.txt").exists())

    def test_display_thins_instead_of_cutting_the_start(self):
        path = "S0,0" + "L50,0" * 100
        pts = path_points(path, [0, 0], 50, 100, limit=10)
        self.assertLessEqual(len(pts), 11)
        self.assertEqual(pts[0][0], 0.0)
        self.assertEqual(pts[-1][0], 100.0)



class CleansetEditTests(Base):
    """B3: Eine zweite Aenderung setzt die erste nicht zurueck."""

    def setUp(self):
        super().setUp()
        write_list(self.root, [24, 26], curr=24)
        self.upload_frame(FRAME_CS, -60)
        self.dev.send = mock.AsyncMock(return_value={"code": 0, "out": [{"piid": 6, "value": 0}]})
        self.web = Web(self.dev, data_dir=self.data)

    def upload_frame(self, cleanset, age):
        path = self.root / "0"
        path.write_text(frame(24, info={"cleanset": cleanset}))
        t = time.time() + age
        os.utime(path, (t, t))

    def change(self, rooms, web=None, **extra):
        async def call():
            request = SimpleNamespace(query={}, json=mock.AsyncMock(return_value={"action": "set_cleanset", "rooms": rooms, **extra}))
            return json.loads((await (web or self.web).room_action(request)).body)
        return asyncio.run(call())

    def sent(self):
        value = self.dev.send.await_args.args[1]["in"][0]["value"]
        return {r[0]: r[1:] for r in json.loads(value)["customeClean"]}

    def test_second_change_keeps_first(self):
        self.assertTrue(self.change({"1": {"suction": 3}})["ok"])
        self.assertTrue(self.change({"2": {"wetness": 20}})["ok"])
        self.assertEqual(self.sent(), {1: [3, 16, 1, 2, 34], 2: [1, 20, 1, 2, 2]})
        self.assertTrue(self.change({"1": {"mode": 1, "route": 3}})["ok"])
        self.assertEqual(self.sent(), {1: [3, 16, 1, 1, 35], 2: [1, 20, 1, 2, 2]})

    def test_same_payload_as_one_change(self):
        for a, b in (({"wetness": 7}, {"route": 2, "mode": 1}), ({"route": 2, "mode": 1}, {"wetness": 7}), ({"times": 3}, {"suction": 0})):
            both = mapactions.build_cleanset(FRAME_CS, {1: {**a, **b}})
            self.assertEqual(mapactions.build_cleanset(mapactions.apply_cleanset(FRAME_CS, {1: a}), {1: b}), both)

    def test_parallel_changes_are_serialised(self):
        async def run():
            async def slow(*_a, **_k):
                await asyncio.sleep(0.02)
                return {"code": 0}
            self.dev.send = mock.AsyncMock(side_effect=slow)
            reqs = [SimpleNamespace(query={}, json=mock.AsyncMock(return_value={"action": "set_cleanset", "rooms": r}))
                    for r in ({"1": {"suction": 3}}, {"2": {"suction": 0}})]
            await asyncio.gather(*(self.web.room_action(r) for r in reqs))
        asyncio.run(run())
        self.assertEqual([self.sent()[r][0] for r in (1, 2)], [3, 0])

    def test_rejected_or_dry_run_is_not_remembered(self):
        self.change({"1": {"suction": 3}}, dry_run=True)
        self.dev.send.return_value = {"code": 0, "out": [{"piid": 6, "value": 1}]}
        self.assertFalse(self.change({"1": {"suction": 3}})["ok"])
        self.dev.send.side_effect = TimeoutError("x")
        self.assertFalse(self.change({"1": {"suction": 3}})["ok"])
        self.assertEqual(self.web.robot().maps.cleanset(), FRAME_CS)

    def test_survives_restart_and_shows_in_ui(self):
        self.change({"1": {"suction": 3}})
        fresh = Web(self.dev, data_dir=self.data)
        self.assertEqual(fresh.robot().maps.cleanset()["1"][0], 3)

    def test_other_map_is_not_affected(self):
        self.change({"1": {"suction": 3}})
        write_list(self.root, [24, 26, 27], curr=26)
        self.assertEqual(self.web.robot().maps.cleanset()["1"][0], 1)

    def test_unsaved_floor_has_its_own_values(self):
        write_list(self.root, [24, 26, 27], curr=30)
        self.change({"1": {"suction": 3}})
        self.assertEqual(self.web.robot().maps.cleanset()["1"][0], 3)
        write_list(self.root, [24, 26], curr=24)
        self.assertEqual(self.web.robot().maps.cleanset()["1"][0], 1)

    def test_live_view_rotates_path(self):
        # Der Kopf der Live-Karte hat x und y gegenueber der Spur vertauscht (#90), die Karte ist um 90 Grad gedreht
        write_list(self.root, [24], curr=24)
        (self.root / "0").write_text(frame(30))
        self.dev.map_path = "S100,50L50,0T100,50l150,50"
        # Die Fahrt (T) stammt aus dem Kopf und liegt deshalb in beiden Ansichten gleich
        move = {"kind": "move", "points": [[2.0, 1.0], [3.0, 1.0]]}
        self.assertEqual(self.web.robot().maps.robot_view("saved")["path"],
                         [{"kind": "sweep", "points": [[2.0, 1.0], [3.0, 1.0]]}, move])
        self.assertEqual(self.web.robot().maps.robot_view("live")["path"],
                         [{"kind": "sweep", "points": [[-1.0, 0.0], [-1.0, -1.0]]}, move])

    def test_path_fit_view(self):
        write_list(self.root, [24], curr=24)
        self.dev.map_path = "S10,10L50,0"
        out = self.web.robot().maps.path_fit_view("saved")
        self.assertEqual((out["ok"], out["view"], out["map_id"], out["width"], len(out["fit"])), (True, "saved", 24, 4, 8))
        self.assertEqual(out["fit"][0]["floor_ratio"], 1.0)
        (self.root / "0").unlink()
        self.assertFalse(self.web.robot().maps.path_fit_view("live")["ok"])

    def test_new_frame_takes_over(self):
        self.change({"1": {"suction": 3}})
        self.change({"2": {"times": 2}})
        # Frame mit der ersten, noch ohne die zweite Aenderung
        self.upload_frame({**FRAME_CS, "1": [3, 16, 1, 1, 2, 34]}, 2)
        self.assertEqual((self.web.robot().maps.cleanset()["1"][0], self.web.robot().maps.cleanset()["2"][2]), (3, 2))
        self.assertEqual(json.loads((self.data / "cleanset_edits.json").read_text())["1/24"].keys(), {"2"})
        # deutlich spaeterer Frame ist massgeblich, z. B. nach einer Aenderung in der App
        self.upload_frame(FRAME_CS, GRACE + 5)
        self.assertEqual(self.web.robot().maps.cleanset(), FRAME_CS)
        self.assertEqual(CleansetEdits(self.data)._edits, {})


if __name__ == "__main__":
    unittest.main()
