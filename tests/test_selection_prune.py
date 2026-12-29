"""pruneSelection der Raum-UI: Auswahl darf keine nicht mehr vorhandenen Raeume enthalten."""
import re
import shutil
import subprocess
import unittest

from ui_source import read


@unittest.skipUnless(shutil.which("node"), "node nicht installiert")
class PruneSelectionTests(unittest.TestCase):
    def run_js(self, body):
        src = read("static/js/rooms.js")
        func = re.search(r"function pruneSelection\(.*?\n", src).group(0)
        out = subprocess.run(["node", "-e", func + body], capture_output=True, text=True, check=True)
        return out.stdout.strip()

    def test_merged_away_room_is_dropped(self):
        # 1 und 2 zusammengefuehrt: Raum 1 existiert nicht mehr, 2 bleibt.
        self.assertEqual(self.run_js(
            "const s=new Set([1]);pruneSelection(s,[{id:2},{id:3}]);console.log(s.size)"), "0")

    def test_valid_selection_is_kept(self):
        self.assertEqual(self.run_js(
            "const s=new Set([2,3]);pruneSelection(s,[{id:2},{id:3},{id:4}]);console.log([...s].join())"), "2,3")

    def test_only_stale_ids_removed(self):
        self.assertEqual(self.run_js(
            "const s=new Set([1,3]);pruneSelection(s,[{id:3}]);console.log([...s].join())"), "3")

    def test_no_rooms_clears_selection(self):
        self.assertEqual(self.run_js("const s=new Set([1]);pruneSelection(s,undefined);console.log(s.size)"), "0")

    def test_render_and_post_use_it(self):
        src = read("static/js/rooms.js")
        # render() beschraenkt die Auswahl auf sichtbare Raeume (ausgeblendete nur bei eingeschaltetem Umschalter)
        self.assertIn("const vis=visibleRooms();", src)
        self.assertIn("pruneSelection(selected,vis);", src)
        self.assertIn("selected.clear()", src)


if __name__ == "__main__":
    unittest.main()
