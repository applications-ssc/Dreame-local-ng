"""mapview: gleiche Ergebnisse wie die frueheren Pixel-Schleifen, nur schnell."""
import binascii
import math
from pathlib import Path
import random
import struct
import sys
import time
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from mapview import ROOM_PALETTE, from_frame_map, path_fit, path_points, path_shift, render_png, room_bboxes, to_frame_map


def ref_rows(img, width, height):
    """Zeilen in Anzeigereihenfolge (oben zuerst), wie render_png sie schreibt."""
    return [img[(height - 1 - y) * width:(height - y) * width] for y in range(height)]


def ref_bboxes(img, width, height):
    boxes = {}
    for y in range(height):
        for x in range(width):
            v = img[y * width + x]
            if 0 < v < 64:
                b = boxes.get(v)
                if b is None:
                    boxes[v] = [x, y, x, y]
                else:
                    b[0] = min(b[0], x); b[1] = min(b[1], y)
                    b[2] = max(b[2], x); b[3] = max(b[3], y)
    return boxes


def ref_png(img, width, height, level=6):
    def rgb(h):
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    room = [rgb(c) for c in ROOM_PALETTE]
    colors = {0: (250, 250, 250), 255: (45, 45, 45), 254: (43, 108, 176), 253: (160, 174, 192),
              252: (160, 160, 160), 251: (210, 80, 80), 250: (235, 180, 100),
              249: (72, 187, 120), 248: (160, 220, 160)}
    scale = 4
    rows = []
    for y in range(height * scale):
        row = bytearray([0])
        raw_y = height - 1 - (y // scale)
        for x in range(width * scale):
            v = img[raw_y * width + (x // scale)]
            if 0 < v < 64:
                c = room[(v - 1) % len(room)]
            elif 100 < v < 200:
                c = room[(v - 101) % len(room)]
            else:
                c = colors.get(v, (120, 120, 120))
            row += bytes(c)
        rows.append(bytes(row))
    W, H = width * scale, height * scale

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", binascii.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!IIBBBBB", W, H, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), level)) + chunk(b"IEND", b""))


def ref_frame_map(pixels):
    data = bytearray(pixels)
    for i, value in enumerate(data):
        if 1 <= value <= 60:
            data[i] = (value << 2) & 0xFF
        elif value == 0:
            data[i] = 0
        elif value in (249, 250, 251, 254):
            data[i] = 248
        elif value == 252:
            data[i] = 244
        else:
            data[i] = 252
    return bytes(data)


def synthetic(width, height, rooms=30, seed=1):
    rnd = random.Random(seed)
    img = bytearray(width * height)
    for rid in range(1, rooms + 1):
        w, h = rnd.randint(3, max(4, width // 6)), rnd.randint(3, max(4, height // 6))
        x0, y0 = rnd.randint(0, width - w), rnd.randint(0, height - h)
        for y in range(y0, y0 + h):
            img[y * width + x0:y * width + x0 + w] = bytes([rid]) * w
    for i in range(0, len(img), 17):
        if img[i] == 0:
            img[i] = rnd.choice([248, 249, 250, 251, 252, 253, 254, 255, 101, 150, 199, 70])
    return bytes(img)


class MapViewTests(unittest.TestCase):
    def test_bboxes_match_reference(self):
        for w, h in ((37, 23), (160, 120)):
            img = synthetic(w, h)
            self.assertEqual(room_bboxes(img, w, h), ref_bboxes(img, w, h))

    def test_png_is_byte_identical_to_reference(self):
        for w, h in ((37, 23), (90, 70)):
            img = synthetic(w, h)
            self.assertEqual(render_png(img, w, h), ref_png(img, w, h))

    def test_frame_map_matches_reference_for_every_value(self):
        everything = bytes(range(256)) * 3
        self.assertEqual(to_frame_map(everything), ref_frame_map(everything))

    def test_empty_map(self):
        self.assertEqual(room_bboxes(bytes(12), 4, 3), {})
        self.assertTrue(render_png(bytes(12), 4, 3).startswith(b"\x89PNG"))

    def test_large_map_is_fast(self):
        w = h = 1200
        img = synthetic(w, h, rooms=40)
        t = time.perf_counter()
        boxes = room_bboxes(img, w, h)
        render_png(img, w, h)
        elapsed = time.perf_counter() - t
        self.assertGreaterEqual(len(boxes), 26)
        self.assertLess(elapsed, 5.0, f"zu langsam: {elapsed:.2f}s")

class FromFrameMapTest(unittest.TestCase):
    def test_rooms_wall_floor_unknown(self):
        frame = bytes([0, 4, 8, 24, 244, 248, 252])
        self.assertEqual(from_frame_map(frame), bytes([0, 1, 2, 6, 252, 249, 255]))

    def test_room_flag_bits_are_ignored(self):
        self.assertEqual(from_frame_map(bytes([5, 6, 7])), bytes([1, 1, 1]))

    def test_roundtrip_for_rooms(self):
        rooms = bytes(range(1, 7))
        self.assertEqual(from_frame_map(to_frame_map(rooms)), rooms)

class LivePathSwapTest(unittest.TestCase):
    # Werte aus einer echten Live-Karte (Kartierung): Kopf left/top = (-5850, -21700), 248 x 566, Raster 50;
    # die Spur (mm) reicht in x von -18085 bis 6346 und in y von -4831 bis 5523.
    ORIGIN, GRID, W, H = (-5850, -21700), 50, 248, 566

    def inside(self, pts):
        return all(0 <= x <= self.W and 0 <= y <= self.H for x, y in pts)

    def test_rotation_puts_path_inside_frame(self):
        raw = "M3402,-4831 M-17081,2863 M-18085,5523 M6346,-4831"
        self.assertTrue(self.inside(path_points(raw, self.ORIGIN, self.GRID, self.H, rotated=True)))
        self.assertFalse(self.inside(path_points(raw, self.ORIGIN, self.GRID, self.H)))

    def test_rotation_with_relative_segments(self):
        a = path_points("M100,-200 L10,20", (0, 0), 50, 100, rotated=True)
        self.assertEqual(a, [[4.0, 99 - 2.0], [3.6, 99 - 2.2]])

    def test_rotation_is_13_px_left_of_mirrored_image(self):
        # Spiegeln an der Bildbreite (#92) zeichnete die Spur dieser Karte 13 px weiter rechts.
        x = path_points("M0,1000", self.ORIGIN, self.GRID, self.H, rotated=True)[0][0]
        mirrored = self.W - 1 - (1000 - self.ORIGIN[0]) / self.GRID
        self.assertAlmostEqual(mirrored - x, 13)


class PathFitTest(unittest.TestCase):
    W, H = 8, 4
    # Zeile 0 ist unten: Boden in den Spalten 0-3 der beiden unteren Zeilen
    PIXELS = bytes([1, 1, 1, 1, 0, 0, 0, 0] * 2 + [0] * 16)

    def fit(self, raw):
        return {(e["swap_xy"], e["flip_x"], e["flip_y"]): e
                for e in path_fit(raw, self.PIXELS, self.W, self.H, (0, 0), 50)}

    def test_unflipped_means_as_displayed(self):
        # Dieselben Punkte, die path_points in die Anzeige zeichnet, muessen im PNG auf Raumfarbe liegen.
        raw = "M10,10 L50,0 L50,50"
        fit = self.fit(raw)
        self.assertEqual(fit[False, False, False]["on_floor"], 3)
        self.assertEqual(fit[False, True, False]["on_floor"], 0)
        self.assertEqual(fit[False, False, True]["on_floor"], 0)
        rows = [bytes(r) for r in ref_rows(self.PIXELS, self.W, self.H)]
        for x, y in path_points(raw, (0, 0), 50, self.H):
            self.assertEqual(rows[math.ceil(y)][int(x)], 1)

    def test_best_orientation_comes_first(self):
        fit = path_fit("M310,10 M360,60", self.PIXELS, self.W, self.H, (0, 0), 50)
        self.assertEqual((fit[0]["swap_xy"], fit[0]["flip_x"], fit[0]["flip_y"], fit[0]["floor_ratio"]), (False, True, False, 1.0))

    def test_points_outside_do_not_count(self):
        e = self.fit("M-10,10 M10,-10 M10,10")[False, False, False]
        self.assertEqual((e["points"], e["inside"], e["on_floor"]), (3, 1, 1))

    def test_empty_path(self):
        self.assertEqual(path_fit("", bytes(4), 2, 2, (0, 0), 50), [])


class PathShiftTest(unittest.TestCase):
    def test_finds_offset_in_display_direction(self):
        w, h = 30, 20
        pixels = bytearray(w * h)
        pts = path_points("M250,250 L50,0 L50,0 L0,50 L0,50 L0,50", (0, 0), 50, h)
        for x, y in pts:  # begehbar ist nur die Spur, 4 Spalten weiter links und 3 Zeilen weiter unten
            pixels[(h - 1 - int(y) - 3) * w + int(x) - 4] = 1
        out = path_shift(pts, bytes(pixels), w, h, reach=6)
        self.assertEqual(out[0], {"dx": -4, "dy": 3, "floor_ratio": 1.0})
        self.assertEqual((out[-1]["dx"], out[-1]["dy"]), (0, 0))

    def test_empty(self):
        self.assertEqual(path_shift([], b"", 0, 0), [])


if __name__ == "__main__":
    unittest.main()


class MapMarkerTests(unittest.TestCase):
    def test_markers(self):
        from mapview import map_markers
        raw = bytearray(27)
        for i, v in ((11, 100), (13, 200), (15, 90)):
            raw[i:i + 2] = v.to_bytes(2, "little", signed=True)
        info = {"ai_obstacle": [[150, 250, 132, 0.87], ["x"]], "sp": [[100, 100]]}
        m = map_markers(bytes(raw), info, [0, 0], 50, 10)
        self.assertEqual(m["charger"], {"px": 2.0, "py": 5.0, "a": 90})
        self.assertEqual(len(m["obstacles"]), 1)
        self.assertEqual((m["obstacles"][0]["type"], m["obstacles"][0]["possibility"]), ("toy", 87))
        self.assertEqual(m["points"], [{"px": 2.0, "py": 7.0}])
        info["ai_obstacle"] = [[150, 250, 140, 0.8, 1234, 2, "k"]]
        o = map_markers(bytes(raw), info, [0, 0], 50, 10)["obstacles"][0]
        self.assertEqual((o["type"], o["code"], o["extra"]), ("unknown", 140, [1234, 2, "k"]))
        info["ai_obstacle"] = [[3050 / 50, 0, 201, 0.88]]
        self.assertEqual(map_markers(bytes(raw), info, [0, 0], 50, 10)["obstacles"][0]["type"], "fixed_furniture")
        raw[11:13] = (32767).to_bytes(2, "little", signed=True)
        self.assertIsNone(map_markers(bytes(raw), {}, [0, 0], 50, 10)["charger"])
        self.assertIsNone(map_markers(bytes(raw[:11]), {}, [0, 0], 50, 10)["charger"])


class MapMarkerRealFormatTests(unittest.TestCase):
    """Formen aus einer echten Karte (Werte gekuerzt, Quelle: Nutzer-Inventar)."""
    def test_carpet_furniture_charger_points(self):
        from mapview import map_markers
        info = {
            "charger": [-404, -37],
            "carpet_polygon": {"1": [[100.0, 200.0, 150.0, 200.0, 150.0, 250.0], 7, 0], "x": "kaputt"},
            "funiture_info": [
                [0, 5, 19, 750, 2350, 0, 8675.0, 1775.0, 0.0, 90.0, 0.0, 0.0, 1.0, 0, 0, 0],
                [0, 5, -1, 2250, 0, 0, 5725.0, -89975.0, 0.0, 180.0, 0.0, 0.0, 1.0, 0, 0, 0],
            ],
            "pointinfo": [{"tpoint": [[8948, 7324, 0, 0]]}],
        }
        m = map_markers(bytes(27), info, [-2550, -2000], 50, 100)
        self.assertEqual(m["charger"]["px"], (-404 + 2550) / 50)
        self.assertEqual(len(m["carpets"]), 1)
        self.assertEqual(m["carpets"][0]["pts"][0], [(100 + 2550) / 50, 99 - (200 + 2000) / 50])
        self.assertEqual(len(m["furniture"]), 1)
        self.assertEqual((m["furniture"][0]["w"], m["furniture"][0]["h"], m["furniture"][0]["a"]), (15.0, 47.0, 90.0))
        self.assertEqual(len(m["points"]), 1)

    def test_furniture_center_real_angles(self):
        from mapview import _furniture_center
        # Winkel 90: unveraendert
        self.assertEqual(_furniture_center(10525.0, 20275.0, 750, 2350, 90.0), (10525.0, 20275.0))
        # Winkel 0 (1500 x 2000): Mitte (7925, 21675), also (w+h)/2 hoeher als gespeichert
        x, y = _furniture_center(7675.0, 19925.0, 1500, 2000, 0.0)
        self.assertAlmostEqual(x, 7925.0)
        self.assertAlmostEqual(y, 21675.0)


class ObstacleNamesTest(unittest.TestCase):
    def test_plugin_codes(self):
        from dreame_local.app.mapview import OBSTACLE_TYPES as T
        self.assertEqual(T[201], "fixed_furniture")
        self.assertEqual({T[135], T[202], T[215]}, {"permanent_stain"})
        self.assertEqual(T[138], "thread")
        for unnamed in (160, 235):
            self.assertNotIn(unnamed, T)
