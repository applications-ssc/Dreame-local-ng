"""Kartenansicht gedreht (mapstr.angle): gemeinsames Drehen von Bild und Overlay, aufrechte Beschriftungen."""
from pathlib import Path
import unittest

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()


class MapRotationViewTests(unittest.TestCase):
    def test_server_sends_angle(self):
        self.assertIn('"map_angle":', SRC)

    def test_rotbox_wraps_image_and_overlay(self):
        i = SRC.index('<div class="rotbox" id="rotbox">')
        self.assertLess(i, SRC.index('<img id="mapimg"'))
        self.assertLess(SRC.index('<img id="mapimg"'), SRC.index('<svg id="overlay"'))
        self.assertIn("rotate('+(-rotA)+'deg)", SRC)

    def test_labels_stay_upright(self):
        self.assertIn("const upr=(x,y)=>", SRC)
        # Raumnamen, Zonen- und Marker-Beschriftung (Marker-Symbole drehen ueber rotate(rotA))
        self.assertGreaterEqual(SRC.count("upr("), 3)
        self.assertIn("' rotate('+rotA+')'", SRC)


if __name__ == "__main__":
    unittest.main()
