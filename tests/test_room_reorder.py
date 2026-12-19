"""Raumliste: eigene Reihenfolge per Ziehen (Quelltextpruefung, ohne aiohttp)."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()


class RoomReorderTests(unittest.TestCase):
    def test_manual_sort_option_first(self):
        self.assertIn('<option value="manual">Eigene Reihenfolge</option>', SRC)

    def test_cursor_and_drag_wiring(self):
        self.assertIn("cursor:ns-resize", SRC)
        for needle in ("roomManualOrder", "setPointerCapture", "function saveManual", "function listIds"):
            self.assertIn(needle, SRC)

    def test_clean_uses_list_order_when_manual(self):
        self.assertIn("sortKey==='manual'?listIds().filter(id=>selected.has(id))", SRC)

    def test_page_script_parses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node fehlt")
        scripts = re.findall(r"<script>(.*?)</script>", SRC, re.S)
        big = max(scripts, key=len)
        big = re.sub(r"@@[^@]*@@", "", big)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "page.js"
            f.write_text(big)
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
