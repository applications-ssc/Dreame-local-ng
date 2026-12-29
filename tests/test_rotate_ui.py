"""Die Kartendrehung hat je Winkel einen Knopf, passend zu mapactions.ROTATIONS."""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapactions

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()


class RotateUiTests(unittest.TestCase):
    def test_one_button_per_angle(self):
        angles = tuple(int(a) for a in re.findall(r'data-rot="(\d+)"', SRC))
        self.assertEqual(angles, mapactions.ROTATIONS)
        self.assertNotIn('id="mapRot"', SRC)

    def test_dialog_wording(self):
        self.assertIn("° drehen?'", SRC)
        self.assertIn("Dreht die Karte auf ", SRC)
        self.assertIn("gegen den Uhrzeigersinn", SRC)
        self.assertNotIn("um '+angle", SRC)

    def test_buttons_locked_until_map_updates(self):
        # Sperre haengt an inflight und pending, nicht nur am Request
        self.assertIn("const off=inflight||!!pending;", SRC)
        self.assertNotIn("rotBtns.forEach(x=>x.disabled=false)", SRC)
        self.assertGreaterEqual(SRC.count("syncRotLock()"), 6)



class MapSelectUiTests(unittest.TestCase):
    def test_no_switch_button_and_immediate_select(self):
        self.assertNotIn('id="mapSelect"', SRC)
        self.assertIn("$('mapSel').onchange=async()", SRC)
        self.assertIn("action:'select_map'", SRC)



class MapTabOrderTests(unittest.TestCase):
    def test_order(self):
        ids = ["fastmap", "reload", "request", "mapSave", "backup", "mapRotBox", "mapMgmt"]
        pos = [SRC.index(f'id="{i}"') for i in ids]
        self.assertEqual(pos, sorted(pos))
        self.assertIn('<select id="mapSel" aria-label="Karte wechseln">', SRC)


if __name__ == "__main__":
    unittest.main()


class LiveMapUiTests(unittest.TestCase):
    def test_live_option_and_view_param(self):
        self.assertIn("o.value='live'", SRC)
        self.assertIn("Live Karte", SRC)
        self.assertIn("'&view='+viewPref", SRC)
        self.assertIn("api/map.png?v='+encodeURIComponent(ver)+'&view='+d.view", SRC)

    def test_live_view_blocks_edit_actions(self):
        self.assertIn("LIVE_BLOCKED=", SRC)
        self.assertIn("data.view==='live'&&LIVE_BLOCKED", SRC.replace("data&&", "data."))



class ClearPathTests(unittest.TestCase):
    def test_mapping_start_and_manual_clear_drop_old_path(self):
        self.assertIn('action == "clear_path"', SRC)
        self.assertIn("self._starts_mapping(body[\"method\"], params)", SRC)
