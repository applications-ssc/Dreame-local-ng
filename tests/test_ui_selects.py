"""Die festen Auswahllisten der Web-UI muessen zu mapping.json passen."""
import json
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from ui_source import SRC
from models import DEFAULT_MODE_OPTIONS, PROFILES, profile

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"


class UiSelectTests(unittest.TestCase):
    def test_options_match_mapping(self):
        html = SRC
        mapping = json.loads((APP / "mapping.json").read_text())
        for select, key in (("suction", "suction"), ("water", "water"), ("mode", "mode")):
            block = re.search(rf'<select id="{select}">(.*?)</select>', html, re.S).group(1)
            options = re.findall(r'<option value="([^"]+)">[^<]+</option>', block)
            expected = [n.lower() for n, v in sorted(mapping[key].items(), key=lambda kv: kv[1]) if v >= 0]
            if select == "mode":  # mopping_after_sweeping nur modellabhaengig (mode_options)
                expected = list(DEFAULT_MODE_OPTIONS)
            self.assertEqual(options, expected, select)

    def test_options_have_german_labels(self):
        html = SRC
        for select in ("suction", "water", "mode"):
            block = re.search(rf'<select id="{select}">(.*?)</select>', html, re.S).group(1)
            for value, label in re.findall(r'<option value="([^"]+)">([^<]+)</option>', block):
                self.assertFalse(value not in ("standard", "turbo") and value == label.lower(), (select, value))
                self.assertNotIn("_", label)

    def test_state_labels_cover_mapping(self):
        html = SRC
        block = re.search(r"state:\{(.*?)\}\n\};", html, re.S).group(1)
        labelled = set(re.findall(r"([A-Z_0-9]+):'", block))
        mapping = json.loads((APP / "mapping.json").read_text())
        self.assertEqual({n for n in mapping["state"]} - labelled, set())

    def test_extra_mode_only_for_mova_r9540h(self):
        self.assertEqual(profile("mova.vacuum.r9540h").mode_options, [*DEFAULT_MODE_OPTIONS, "mopping_after_sweeping"])
        for model in ("dreame.vacuum.r2469a", "mova.vacuum.other", ""):
            self.assertEqual(profile(model).mode_options, list(DEFAULT_MODE_OPTIONS))

    def test_extra_modes_exist_in_mapping(self):
        mapping = json.loads((APP / "mapping.json").read_text())
        names = {n.lower() for n in mapping["mode"]}
        for modes in (p.extra_modes for p in PROFILES.values()):
            self.assertTrue(set(modes) <= names)


if __name__ == "__main__":
    unittest.main()
