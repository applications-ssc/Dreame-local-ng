"""Hindernisliste festhalten (obstacles.py); synthetische Frames."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapblob
import obstacles


def encode(info, map_id=15):
    raw = bytearray(27)
    raw[0:2] = map_id.to_bytes(2, "little")
    raw[19:21] = (1).to_bytes(2, "little")
    raw[21:23] = (1).to_bytes(2, "little")
    plain = bytes(raw) + b"\x00" + json.dumps(info).encode()
    return base64.b64encode(zlib.compress(plain)).decode().replace("/", "_").replace("+", "-")


class ObstacleStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_decode_roundtrip(self):
        dec = mapblob.decode_map_text(encode({"a": 1}))
        self.assertEqual(dec[3], {"a": 1})
        self.assertIsNone(mapblob.decode_map_text("kein blob"))

    def test_empty_or_missing_not_remembered(self):
        self.assertFalse(obstacles.remember_from_text(self.dir, encode({"ai_obstacle": []})))
        self.assertFalse(obstacles.remember_from_text(self.dir, encode({})))
        self.assertIsNone(obstacles.load(self.dir))

    def test_remember_and_keep_until_newer(self):
        first = [[1, 2, 130, 0.9]]
        self.assertTrue(obstacles.remember_from_text(self.dir, encode({"ai_obstacle": first})))
        self.assertFalse(obstacles.remember_from_text(self.dir, encode({"ai_obstacle": first})))
        # ein leerer Ruhe-Frame loescht nichts
        obstacles.remember_from_text(self.dir, encode({"ai_obstacle": []}))
        self.assertEqual(obstacles.load(self.dir, 15)["ai_obstacle"], first)
        self.assertIsNone(obstacles.load(self.dir, 3))  # andere Karte
        second = [[5, 6, 133, 0.8]]
        self.assertTrue(obstacles.remember_from_text(self.dir, encode({"ai_obstacle": second})))
        self.assertEqual(obstacles.load(self.dir, 15)["ai_obstacle"], second)


if __name__ == "__main__":
    unittest.main()
