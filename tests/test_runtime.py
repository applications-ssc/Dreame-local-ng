"""Laufzeit und Speicher (L1 bis L6): Zwischenspeicher, Upload-Grenzen, gebuendeltes Schreiben und Senden."""
import asyncio
import json
import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import device as device_mod
import frames
import ha
import mapblob
from mapblob import MapFrame
from test_ha_discovery import HaDiscoveryBase
from test_map_layer import Base, frame, write_list
import uploads
from web import Web


def status(value, siid=6):
    return json.dumps({"data": {"method": "properties_changed", "params": [{"siid": siid, "piid": 1, "value": value}]}}).encode()


class LiveMapTests(Base):
    """L1 und L6."""

    def setUp(self):
        super().setUp()
        write_list(self.root, [24, 31], curr=24)
        self.dev.props["6.1"] = frame(5, "P", frame_id=7, x=10)

    def blob(self):
        return MapFrame.parse(asyncio.run(frames.live_map_blob(self.dev)))

    def test_packed_only_when_something_changed(self):
        with mock.patch.object(MapFrame, "encode", autospec=True, side_effect=MapFrame.encode) as encode:
            def calls():
                encode.reset_mock()
                out = self.blob()
                return encode.call_count, out
            self.assertEqual(calls()[0], 1)
            self.assertEqual(calls()[0], 0)
            self.dev.props["6.1"] = frame(5, "P", frame_id=8, x=20)
            count, out = calls()
            self.assertEqual((count, out.frame_id, out.geometry["robot_x"], out.map_id), (1, 8, 20, 24))
            self.dev.map_path = "S1,1"
            count, out = calls()
            self.assertEqual((count, out.info["tr"]), (1, "S1,1"))
            self.dev.map_path = ""  # neue Reinigung: die alte Spur darf nicht haengen bleiben
            count, out = calls()
            self.assertEqual((count, "tr" in out.info), (1, False))
            write_list(self.root, [24, 31], curr=31)
            count, out = calls()
            self.assertEqual((count, out.map_id), (1, 31))

    def test_saved_map_is_converted_once(self):
        with mock.patch.object(frames, "to_frame_map", side_effect=frames.to_frame_map) as convert:
            for i in range(3):
                self.dev.props["6.1"] = frame(5, "P", frame_id=i)
                self.assertEqual(self.blob().pixels, bytes([4]) * 12)  # Raum 1 -> 1 << 2
        self.assertEqual(convert.call_count, 1)

    def test_relay_replaces_i_frames_and_renames_p_frames(self):
        relay = frames.FrameRelay(self.dev)

        async def run(value):
            self.dev.props["6.1"] = value
            out = json.loads(await relay.transform(status(value)))
            return MapFrame.parse(out["data"]["params"][0]["value"])

        p = asyncio.run(run(frame(5, "P", frame_id=9, info={"tr": "S1,1"})))
        self.assertEqual((p.map_id, p.kind, p.frame_id, p.pixels), (24, "P", 9, bytes([1]) * 12))
        i = asyncio.run(run(frame(5, "I", frame_id=10, x=33, info={"tr": "L2,2", "timestamp_ms": 5})))
        self.assertEqual((i.map_id, i.kind, i.frame_id, i.geometry["robot_x"]), (24, "I", 10, 33))
        self.assertEqual({k: i.info[k] for k in ("ris", "fsm", "tr", "timestamp_ms")},
                         {"ris": 2, "fsm": 1, "tr": "S1,1L2,2", "timestamp_ms": 5})

    def test_relay_leaves_everything_else_alone(self):
        relay = frames.FrameRelay(self.dev)
        write_list(self.root, [24], curr=99)  # neue, ungespeicherte Etage
        for payload in (status(frame(5, "P")), status(frame(5, "P"), siid=3), status("kaputt"), b"{", b"[]", b""):
            self.assertIs(asyncio.run(relay.transform(payload)), payload)
        self.assertEqual(self.dev.map_path, "")

    def test_map_work_runs_outside_the_event_loop(self):
        threads = []
        encode = MapFrame.encode

        def traced(frame):
            threads.append(threading.current_thread())
            return encode(frame)

        with mock.patch.object(MapFrame, "encode", traced):
            asyncio.run(frames.live_map_blob(self.dev))
            asyncio.run(frames.FrameRelay(self.dev).transform(status(frame(5, "P"))))
        self.assertEqual(len(threads), 2)
        self.assertNotIn(threading.main_thread(), threads)


class StateTests(Base):
    """L2."""

    def test_props_only_on_request_and_never_the_live_map(self):
        self.dev.props.update({"6.1": "KARTE", "3.1": 55})

        async def run():
            async with TestClient(TestServer(Web(self.dev, data_dir=self.data).app)) as c:
                return [await (await c.get("/api/state" + q)).json() for q in ("", "?props=0")]

        full, small = asyncio.run(run())
        self.assertEqual(full["props"]["BATTERY_LEVEL"], 55)
        self.assertNotIn("MAP_DATA", full["props"])
        self.assertNotIn("KARTE", json.dumps(full))
        self.assertNotIn("props", small)
        self.assertEqual({k: v for k, v in full.items() if k != "props"}, small)


class HaPublishTests(HaDiscoveryBase):
    """L3."""

    def connected(self):
        br = self.bridge()
        br.start()
        br._on_connect(br.client, None, None, 0)
        br.client.publish.reset_mock()
        return br

    def test_only_changes_are_sent(self):
        br = self.connected()
        br.publish_state()
        self.assertEqual(self.published(), {})
        br.dev.props["6.1"] = "KARTE"
        br.publish_state()
        self.assertEqual(self.published(), {})
        br.dev.props["3.1"] = 42
        br.publish_state()
        sent = self.published()
        self.assertEqual(set(sent), {"dreame_local/123/vacuum/attributes", "dreame_local/123/sensor/battery/state"})
        self.assertEqual(sent["dreame_local/123/sensor/battery/state"], "42")
        self.assertNotIn("MAP_DATA", json.loads(sent["dreame_local/123/vacuum/attributes"])["props"])

    def test_everything_again_after_reconnect(self):
        br = self.connected()
        br._on_connect(br.client, None, None, 0)
        state = {t for t in self.published() if t.startswith("dreame_local/")}
        self.assertEqual(len(state), 18)

    def test_changes_are_collected(self):
        br = self.connected()

        async def run():
            with mock.patch.object(ha, "PUBLISH_DELAY", 0.05):
                for level in (10, 11, 12):
                    br.dev.props["3.1"] = level
                    br.state_changed()
                self.assertEqual(self.published(), {})
                await asyncio.sleep(0.15)
        asyncio.run(run())
        battery = [c.args[1] for c in br.client.publish.call_args_list if c.args[0].endswith("/battery/state")]
        self.assertEqual(battery, ["12"])

    def test_nothing_is_sent_after_stop(self):
        br = self.connected()
        br.stop()
        br.client.publish.reset_mock()
        br.dev.props["3.1"] = 1
        br.publish_state()
        self.assertEqual(self.published(), {})


class UploadTests(Base):
    """L4."""

    def serve(self, scenario):
        target = self.data / "uploads" / "x" / "9"

        async def put(request):
            return web.Response(text=str(await uploads.receive(request, target)))

        async def run():
            app = web.Application(client_max_size=1)
            app.router.add_put("/", put)
            async with TestServer(app) as server:
                await scenario(server, target)
        asyncio.run(run())

    def files(self):
        return sorted(p.name for p in (self.data / "uploads" / "x").iterdir())

    def test_limit_with_and_without_content_length(self):
        async def chunks():
            for _ in range(5):
                yield b"x" * 300

        async def scenario(server, target):
            async with ClientSession() as http:
                self.assertEqual((await http.put(server.make_url("/"), data=b"alt" * 100)).status, 200)
                for body in (b"x" * 1001, chunks()):
                    self.assertEqual((await http.put(server.make_url("/"), data=body)).status, 413)
                self.assertEqual((await http.put(server.make_url("/"), data=b"x" * 1000)).status, 200)
            self.assertEqual(self.files(), ["9"])

        with mock.patch.object(uploads, "MAX_UPLOAD", 1000):
            self.serve(scenario)

    def test_aborted_upload_leaves_nothing_behind(self):
        async def scenario(server, target):
            target.parent.mkdir(parents=True)
            target.write_text("alt")
            _, w = await asyncio.open_connection(server.host, server.port)
            w.write(b"PUT / HTTP/1.1\r\nHost: x\r\nContent-Length: 1000\r\n\r\nhalb")
            for _ in range(100):
                if len(self.files()) == 2:
                    break
                await asyncio.sleep(0.02)
            self.assertEqual(len(self.files()), 2)
            w.transport.abort()
            for _ in range(100):
                if len(self.files()) == 1:
                    break
                await asyncio.sleep(0.02)
            self.assertEqual((self.files(), target.read_text()), (["9"], "alt"))
        self.serve(scenario)

    def test_cleanup_only_touches_partials_and_old_logs(self):
        root, old = self.data / "uploads", time.time() - 31 * 86400
        keep = ["ali_dreame/u/1/9", "ali_dreame/u/1/9.frame", "ali_dreame/1/100", "ali_dreame/2026/12/30/9",
                "ali_dreame/2026/12/30/u/notiz.txt", "anderes/2026/12/30/1_101010.log"]
        logs = ["ali_dreame/2026/11/01/u/1_101010.tar.gz", "ali_dreame/2026/11/02/1_101010.log"]
        fresh = "ali_dreame/2026/12/29/u/1_101010.log"
        for name in (*keep, *logs, fresh, "ali_dreame/u/1/9.abc.part"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")
            if name != fresh:
                os.utime(path, (old, old))
        self.assertEqual((uploads.remove_partials(root), uploads.remove_old_logs(root)), (1, 2))
        left = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
        self.assertEqual(left, sorted([*keep, fresh]))
        self.assertFalse((root / "ali_dreame/2026/11").exists())
        self.assertEqual((uploads.remove_partials(self.data / "x"), uploads.remove_old_logs(self.data / "x")), (0, 0))

    def test_log_pattern_matches_the_names_handed_out(self):
        for uid in ("u", ""):
            self.dev.uid = uid
            self.assertTrue(uploads._LOG.fullmatch(self.dev._pack_name("tar.gz")))


class PathSaveTests(Base):
    """L5."""

    def read(self):
        return [(self.data / n).read_text() if (self.data / n).exists() else None for n in ("map_path.txt", "map_path_full.txt")]

    def test_segments_are_collected_and_written_together(self):
        async def run():
            with mock.patch.object(device_mod, "PATH_SAVE_DELAY", 0.05), \
                    mock.patch.object(device_mod, "write_atomic", side_effect=device_mod.write_atomic) as write:
                for i in range(20):
                    self.dev.add_map_path(f"L{i + 1},1")
                self.assertEqual((write.call_count, self.read()), (0, [None, None]))
                await asyncio.sleep(0.15)
                self.assertEqual((write.call_count, self.read()), (2, [self.dev.map_path] * 2))
                self.dev.add_map_path("L99,9")
                self.dev.save_map_path()  # wie beim Beenden
                self.assertEqual(self.read(), [self.dev.map_path] * 2)
        asyncio.run(run())

    def test_cleared_path_does_not_come_back(self):
        async def run():
            with mock.patch.object(device_mod, "PATH_SAVE_DELAY", 0.02):
                self.dev.add_map_path("S1,1")
                self.dev.clear_map_path()
                await asyncio.sleep(0.06)
        asyncio.run(run())
        self.dev.save_map_path()
        self.assertEqual(self.read(), [None, None])

    def test_failed_write_is_repeated(self):
        with mock.patch.object(device_mod, "write_atomic", side_effect=OSError):
            self.dev.add_map_path("S1,1")
        self.dev.add_map_path("L2,2")
        self.assertEqual(self.read(), ["S1,1L2,2"] * 2)


class PackTests(unittest.TestCase):
    def test_level_is_fast_and_readable(self):
        self.assertLess(mapblob.PACK_LEVEL, 6)
        self.assertEqual(MapFrame.parse(MapFrame.parse(frame(3)).encode()).raw, MapFrame.parse(frame(3)).raw)


if __name__ == "__main__":
    unittest.main()
