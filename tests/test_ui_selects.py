"""Die festen Auswahllisten der Web-UI muessen zu mapping.json passen."""
import json
from pathlib import Path
import re
import unittest

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"


class UiSelectTests(unittest.TestCase):
    def test_options_match_mapping(self):
        html = (APP / "web.py").read_text()
        mapping = json.loads((APP / "mapping.json").read_text())
        for select, key in (("suction", "suction"), ("water", "water"), ("mode", "mode")):
            block = re.search(rf'<select id="{select}">(.*?)</select>', html, re.S).group(1)
            options = re.findall(r"<option>(.*?)</option>", block)
            expected = [n.lower() for n, v in sorted(mapping[key].items(), key=lambda kv: kv[1]) if v >= 0]
            self.assertEqual(options, expected, select)


if __name__ == "__main__":
    unittest.main()
