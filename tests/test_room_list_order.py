"""Room list: no drag-and-drop reordering and no "own order" sort (source check, no aiohttp)."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()


class RoomListOrderTests(unittest.TestCase):
    def test_no_manual_sort_option(self):
        self.assertNotIn("Eigene Reihenfolge", SRC)
        self.assertNotIn('value="manual"', SRC)

    def test_no_room_list_drag_code(self):
        for needle in ("roomManualOrder", "saveManual", "manualIndex", "canreorder"):
            self.assertNotIn(needle, SRC)

    def test_clean_sends_selection_order(self):
        self.assertIn("const ids=[...selected];", SRC)

    def test_stored_manual_sort_falls_back(self):
        self.assertIn("v!=='manual'?v:'order'", SRC)

    def test_page_script_parses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node missing")
        big = max(re.findall(r"<script>(.*?)</script>", SRC, re.S), key=len)
        big = re.sub(r"@@[^@]*@@", "", big)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "page.js"
            f.write_text(big)
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
