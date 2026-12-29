"""Raumliste: Modus, Saugstufe und Feuchtigkeit je Raum; Name und Version (Textpruefung am Quelltext)."""
import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "dreame_local"
SRC = (APP / "app" / "web.py").read_text(encoding="utf-8")


class RoomParamTests(unittest.TestCase):
    def test_room_controls_numeric_and_switch(self):
        self.assertIn("function csControl(r,k,name)", SRC)
        self.assertIn("[0,1,2,3].map(n=>[n,String(n)])", SRC)  # Saugkraft numerisch
        self.assertIn("el.min=1;el.max=32", SRC)               # Feuchtigkeit numerisch
        self.assertIn('id="ccSw"', SRC)
        self.assertIn('id="cc"', SRC)
        self.assertIn("set:'CUSTOMIZED_CLEANING'", SRC)

    def test_clean_sends_per_room_params(self):
        self.assertIn("post({action:'clean',ids,times,params}", SRC)
        self.assertIn('per_room = body.get("params")', SRC)
        self.assertIn('want.get("wetness")', SRC)

    def test_wording(self):
        self.assertNotIn("Umbenennen steht bei jedem Raum", SRC)
        self.assertNotIn("Wassermenge", SRC)
        self.assertIn("max-width:min(22rem,100%)", SRC)

    def test_home_selects_and_water_labels(self):
        self.assertNotIn("nicht gesetzt", SRC)
        self.assertIn("water:{low:'Fast trocken',medium:'Feucht',high:'Nass'}", SRC)
        self.assertIn('<label for="water">Wischfeuchtigkeit</label>', SRC)

    def test_sync_chip_in_stage_row(self):
        self.assertLess(SRC.index('id="sync"'), SRC.index('role="group" aria-label="Zoom"'))

    def test_name_and_version(self):
        self.assertIn('<div class="brand">Dreame Local NG', SRC)
        main = (APP / "app" / "main.py").read_text(encoding="utf-8")
        cfg = (APP / "config.yaml").read_text(encoding="utf-8")
        self.assertIn('VERSION = "0.11.1"', main)
        self.assertIn('version: "0.11.1"', cfg)
        self.assertTrue(cfg.startswith("name: Dreame Local NG"))


if __name__ == "__main__":
    unittest.main()
