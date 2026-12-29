"""pruneSelection der Raum-UI: Auswahl darf keine nicht mehr vorhandenen Raeume enthalten."""
import unittest

from ui_source import read, run_module


class PruneSelectionTests(unittest.TestCase):
    def prune(self, selected, rooms):
        return run_module("import {pruneSelection} from './lib/rooms.js';\n"
                          f"const s=new Set({selected});pruneSelection(s,{rooms});const out=[...s];")

    def test_merged_away_room_is_dropped(self):
        # 1 und 2 zusammengefuehrt: Raum 1 existiert nicht mehr, 2 bleibt.
        self.assertEqual(self.prune([1], "[{id:2},{id:3}]"), [])

    def test_valid_selection_is_kept(self):
        self.assertEqual(self.prune([2, 3], "[{id:2},{id:3},{id:4}]"), [2, 3])

    def test_only_stale_ids_removed(self):
        self.assertEqual(self.prune([1, 3], "[{id:3}]"), [3])

    def test_no_rooms_clears_selection(self):
        self.assertEqual(self.prune([1], "undefined"), [])

    def test_render_and_post_use_it(self):
        src = read("static/js/rooms.js")
        # render() beschraenkt die Auswahl auf sichtbare Raeume (ausgeblendete nur bei eingeschaltetem Umschalter)
        self.assertIn("const vis=visibleRooms();", src)
        self.assertIn("pruneSelection(selected,vis);", src)
        self.assertIn("selected.clear()", src)


if __name__ == "__main__":
    unittest.main()
