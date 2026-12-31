"""Betriebsarten je Modell muessen zu mapping.json passen."""
import json
from pathlib import Path
import sys
import unittest

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"
sys.path.insert(0, str(APP))
from models import DEFAULT_MODE_OPTIONS, PROFILES, profile


class ModelModeTests(unittest.TestCase):
    def test_extra_mode_only_for_mova_r9540h(self):
        self.assertEqual(profile("mova.vacuum.r9540h").mode_options, [*DEFAULT_MODE_OPTIONS, "mopping_after_sweeping"])
        for model in ("dreame.vacuum.r2469a", "mova.vacuum.other", ""):
            self.assertEqual(profile(model).mode_options, list(DEFAULT_MODE_OPTIONS))

    def test_extra_modes_exist_in_mapping(self):
        mapping = json.loads((APP / "mapping.json").read_text(encoding="utf-8"))
        names = {n.lower() for n in mapping["mode"]}
        for modes in (p.extra_modes for p in PROFILES.values()):
            self.assertTrue(set(modes) <= names)


if __name__ == "__main__":
    unittest.main()
