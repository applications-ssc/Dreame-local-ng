"""Roboterposition aus dem Frame-Kopf und Umrechnung in Bildpixel."""
import base64
import json
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapblob
from mapview import path_points, path_view, robot_marker


def frame(x, y, a, w=2, h=2, info=None, with_image=True):
    hdr = bytearray(27)
    hdr[4] = ord("P")
    hdr[5:11] = struct.pack("<hhh", x, y, a)
    hdr[19:21] = w.to_bytes(2, "little")
    hdr[21:23] = h.to_bytes(2, "little")
    raw = bytes(hdr)
    if with_image:
        raw += bytes(w * h) + json.dumps(info or {}).encode()
    return base64.b64encode(zlib.compress(raw)).decode()


class RobotPosition(unittest.TestCase):
    def test_reads_header(self):
        self.assertEqual(mapblob.frame_robot(frame(-1200, 3400, 90)), {"x": -1200, "y": 3400, "a": 90})

    def test_header_only_frame(self):
        self.assertEqual(mapblob.frame_robot(frame(10, 20, 30, with_image=False)), {"x": 10, "y": 20, "a": 30})

    def test_invalid_values(self):
        self.assertIsNone(mapblob.frame_robot(frame(10, 20, 32767)))
        self.assertIsNone(mapblob.frame_robot(frame(32767, 20, 5)))
        self.assertIsNone(mapblob.frame_robot(frame(10, 20, 5, info={"nr": 1})))
        self.assertIsNone(mapblob.frame_robot(""))
        self.assertIsNone(mapblob.frame_robot("kein base64"))

    def test_marker_pixels(self):
        m = robot_marker({"x": 1000, "y": 500, "a": 45}, (-500, 0), 50, 100)
        self.assertEqual((m["px"], m["py"]), (30.0, 89.0))
        self.assertIsNone(robot_marker(None, (0, 0), 50, 10))

    def test_path_points(self):
        pts = path_points("M0,0L50,50L50,0", (0, 0), 50, 10)
        self.assertEqual(pts, [[0.0, 9.0], [1.0, 8.0], [2.0, 8.0]])

    def test_path_view_separates_kinds(self):
        view = path_view("S0,0L50,0W50,50L50,0M0,0L50,0T0,0l100,0", (0, 0), 50, 10)
        self.assertEqual([s["kind"] for s in view], ["sweep", "both", "mop", "move"])
        self.assertEqual(view[1]["points"], [[1.0, 8.0], [2.0, 8.0]])

    def test_path_view_thins_but_keeps_ends(self):
        view = path_view("S0,0" + "L50,0" * 100 + "M0,0L50,0", (0, 0), 50, 10, limit=10)
        self.assertEqual([(s["points"][0][0], s["points"][-1][0]) for s in view], [(0.0, 100.0), (0.0, 1.0)])
        self.assertLessEqual(sum(len(s["points"]) for s in view), 14)


if __name__ == "__main__":
    unittest.main()
