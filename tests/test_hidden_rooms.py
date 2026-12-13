"""Ausgeblendete Raeume (delsr) im Kartenbild und Nachbarschaftspruefung (nei_id)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapactions
from mapview import hide_rooms, render_png

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()
INFO = {"seg_inf": {"1": {"nei_id": [2]}, "2": {"nei_id": [1, 3]}, "3": {"nei_id": [2]}, "4": {}}}


class HiddenRoomsTests(unittest.TestCase):
    def test_hide_rooms_only_listed_ids(self):
        img = bytes([0, 1, 2, 3, 255, 254])
        self.assertEqual(hide_rooms(img, [2, 3]), bytes([0, 1, 0, 0, 255, 254]))

    def test_hide_rooms_noop_and_invalid(self):
        img = bytes([0, 1, 2])
        self.assertIs(hide_rooms(img, []), img)
        self.assertEqual(hide_rooms(img, [0, 64, 255, "x"]), img)

    def test_render_png_hidden_differs(self):
        img = bytes([1, 1, 2, 2])
        self.assertNotEqual(render_png(img, 2, 2), render_png(img, 2, 2, hidden=[2]))
        self.assertEqual(render_png(bytes([1, 1, 0, 0]), 2, 2), render_png(bytes([1, 1, 2, 2]), 2, 2, hidden=[2]))

    def test_neighbor_ids(self):
        self.assertEqual(mapactions.neighbor_ids(INFO, 2), [1, 3])
        self.assertIsNone(mapactions.neighbor_ids(INFO, 4))
        self.assertIsNone(mapactions.neighbor_ids(INFO, 9))
        self.assertIsNone(mapactions.neighbor_ids(None, 1))

    def test_merge_adjacency(self):
        self.assertTrue(mapactions.merge_adjacency(INFO, 1, 2))
        self.assertTrue(mapactions.merge_adjacency(INFO, 3, 2))
        self.assertFalse(mapactions.merge_adjacency(INFO, 1, 3))
        self.assertIsNone(mapactions.merge_adjacency(INFO, 4, 9))
        self.assertIsNone(mapactions.merge_adjacency({}, 1, 2))

    def test_one_sided_entry_counts(self):
        info = {"seg_inf": {"1": {"nei_id": [2]}, "2": {}}}
        self.assertTrue(mapactions.merge_adjacency(info, 2, 1))

    def test_ui_wiring(self):
        self.assertIn("function visibleRooms()", SRC)
        self.assertIn('id="showHidden"', SRC)
        self.assertIn('id="mapName"', SRC)
        self.assertIn("nicht benachbart", SRC)

    def test_listhead_buttons_compact(self):
        for b in ("showHidden", "selAll", "selNone"):
            self.assertIn('class="btn sm" id="%s"' % b, SRC)
        # Folgezustand: ausgeblendet = offenes Auge, sichtbar = geschlossenes
        self.assertIn("ICON(showHidden?'eye-off':'eye')", SRC)

    def test_map_title_format(self):
        self.assertIn("function mapTitle(id,name,w,h){return '#'+id+': '+(name||'ohne Namen')+(w&&h?' ('+w+' x '+h+')':'')}", SRC)
        self.assertIn("' - aktiv'", SRC)
        self.assertNotIn("Räume geladen", SRC)
        self.assertNotIn("' · '+it.angle", SRC)


if __name__ == "__main__":
    unittest.main()
