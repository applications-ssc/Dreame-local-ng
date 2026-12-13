"""Bodenmuster im Kartenbild (Holz vertikal/horizontal, Fliese)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import roomattrs
from mapview import floor_kinds, render_png


class FloorPatternTests(unittest.TestCase):
    img = bytes([1] * 10 * 10)

    def test_floor_kinds_from_attrs(self):
        info = {"seg_inf": {"1": {"material": 1, "direction": 1}, "2": {"material": 1, "direction": 0},
                            "3": {"material": 2, "direction": 0}, "4": {}}}
        kinds = floor_kinds(roomattrs.room_attributes(info))
        self.assertEqual(kinds, {1: "wood_v", 2: "wood_h", 3: "tile"})

    def test_no_floors_is_plain_render(self):
        self.assertEqual(render_png(self.img, 10, 10, floors={}), render_png(self.img, 10, 10))
        self.assertEqual(render_png(self.img, 10, 10, floors={1: "bogus"}), render_png(self.img, 10, 10))

    def test_each_pattern_differs_from_plain_and_each_other(self):
        plain = render_png(self.img, 10, 10)
        pngs = {k: render_png(self.img, 10, 10, floors={1: k}) for k in ("wood_v", "wood_h", "tile")}
        for p in pngs.values():
            self.assertNotEqual(p, plain)
            self.assertTrue(p.startswith(b"\x89PNG"))
        self.assertEqual(len(set(pngs.values())), 3)

    def test_hidden_room_gets_no_pattern(self):
        self.assertEqual(render_png(self.img, 10, 10, hidden=[1], floors={1: "tile"}),
                         render_png(self.img, 10, 10, hidden=[1]))

    def test_pattern_only_on_room_pixels(self):
        img = bytes([1] * 5 + [0] * 5) * 10  # linke Haelfte Raum 1, rechte Haelfte leer
        a = render_png(img, 10, 10, floors={1: "wood_v"})
        b = render_png(bytes([0] * 100), 10, 10)
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main()
