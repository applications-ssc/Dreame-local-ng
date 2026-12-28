"""Bodenart wird direkt in der Raumliste gesetzt (Auswahl im Chip + Bestaetigungsdialog)."""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapactions

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()


class FloorInplaceTests(unittest.TestCase):
    def test_old_map_tab_control_removed(self):
        for token in ('id="floorSel"', 'id="floorSet"', 'id="floorOpt"'):
            self.assertNotIn(token, SRC)

    def test_inplace_select_confirms_without_hint(self):
        self.assertIn("function floorSelect(r,name)", SRC)
        self.assertIn("sel.onchange=async()=>", SRC)
        self.assertIn("action:'set_floor',id:r.id,material,direction", SRC)
        self.assertNotIn("Tasshack-Issue 1877", SRC)

    def test_options_match_payload_values(self):
        pairs = re.findall(r"\['(\d),(\d)','[^']+'\]", SRC.split("const FLOORS=")[1].split("];")[0])
        # Holz und Fliese bleiben wie geprueft; dazu Kein Material und die Teppichtypen (Tasshack, ungeprueft)
        self.assertEqual(pairs, [("0", "0"), ("1", "0"), ("1", "1"), ("2", "0"), ("5", "0"), ("6", "0"), ("7", "0")])
        self.assertIn("['1,0','Holz · horizontal'],['1,1','Holz · vertikal'],['2,0','Fliese']", SRC)
        for m, d in pairs:
            mapactions.build_map_payload("set_floor", id=1, material=int(m), direction=int(d), map_id=7)

    def test_disabled_while_busy(self):
        self.assertIn("if(e.flr)put(e.flr,'disabled',off)", SRC)


if __name__ == "__main__":
    unittest.main()
