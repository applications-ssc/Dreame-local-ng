"""ai_obstacle aus Frame, Live-Frame oder Archiv; synthetische Karten."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
try:
    import aiohttp  # noqa: F401
    from web import Web
except ImportError:  # aiohttp fehlt in manchen Umgebungen
    Web = None


def encode(info, map_id=15):
    raw = bytearray(27)
    raw[0:2] = map_id.to_bytes(2, "little")
    raw[19:21] = (1).to_bytes(2, "little")
    raw[21:23] = (1).to_bytes(2, "little")
    plain = bytes(raw) + b"\x00" + json.dumps(info).encode()
    return base64.b64encode(zlib.compress(plain)).decode().replace("/", "_").replace("+", "-")


class Dev:
    did, uid = "d1", ""
    props: dict = {}


@unittest.skipIf(Web is None, "aiohttp nicht installiert")
class ObstacleSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.w = object.__new__(Web)
        self.w.data_dir = Path(self.tmp.name)
        self.w.dev = Dev()
        self.w._live_text = None

    def archive(self, slot, name, info, map_id=15):
        d = self.w.data_dir / "map_archive" / "d1" / slot
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(encode(info, map_id))

    def test_map_wins(self):
        info = {"ai_obstacle": [[1, 2, 130, 0.9]]}
        self.assertIs(self.w._marker_info(info, 15), info)
        self.assertEqual(self.w._obstacle_source, "map")

    def test_archive_fallback_skips_empty_and_other_map(self):
        self.archive("0", "20260101T000000Z_00.bin", {"ai_obstacle": [[1, 2, 130, 0.9]]})
        self.archive("0", "20260102T000000Z_00.bin", {"ai_obstacle": []})
        self.archive("1", "20260103T000000Z_00.bin", {"ai_obstacle": [[9, 9, 131, 0.5]]}, map_id=3)
        out = self.w._marker_info({}, 15)
        self.assertEqual(out["ai_obstacle"], [[1, 2, 130, 0.9]])
        self.assertTrue(self.w._obstacle_source.startswith("archive_0/"))

    def test_other_slot_in_upload_folder(self):
        from device import upload_root
        root = upload_root(self.w.data_dir, self.w.dev.uid, self.w.dev.did)
        root.mkdir(parents=True, exist_ok=True)
        (root / "3").write_text(encode({"ai_obstacle": [[5, 6, 133, 0.9]]}))
        out = self.w._marker_info({}, 15)
        self.assertEqual(out["ai_obstacle"], [[5, 6, 133, 0.9]])
        self.assertEqual(self.w._obstacle_source, "frame_3")

    def test_saved_list_used_when_frames_empty(self):
        import obstacles
        obstacles.save(self.w.data_dir, 15, [[7, 8, 130, 0.9]])
        out = self.w._marker_info({}, 15)
        self.assertEqual(out["ai_obstacle"], [[7, 8, 130, 0.9]])
        self.assertTrue(self.w._obstacle_source.startswith("saved@"))

    def test_nothing_found(self):
        self.archive("0", "20260102T000000Z_00.bin", {"ai_obstacle": []})
        self.assertEqual(self.w._marker_info({}, 15), {})
        self.assertIsNone(self.w._obstacle_source)


if __name__ == "__main__":
    unittest.main()
