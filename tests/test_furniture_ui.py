"""Moebel: Tiefe liegt in Richtung des Winkels (rotate(a - 90)); Karomuster."""
from pathlib import Path
import unittest

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()


class FurnitureUiTests(unittest.TestCase):
    def test_rotation_depth_follows_angle(self):
        self.assertIn("rotate('+(f.a-90)+')", SRC)
        self.assertNotIn("rotate('+(2*f.a)+')", SRC)
        self.assertNotIn("rotate('+f.a+')", SRC)

    def test_checker_pattern_for_furniture(self):
        self.assertIn('<pattern id="furnChk"', SRC)
        self.assertIn(".mk-furn rect.chk{fill:url(#furnChk)", SRC)
        self.assertIn("furnChk.setAttribute('patternTransform'", SRC)


if __name__ == "__main__":
    unittest.main()
