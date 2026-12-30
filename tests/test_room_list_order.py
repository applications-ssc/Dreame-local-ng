"""Room list: no drag-and-drop reordering and no "own order" sort (source check, no aiohttp)."""
import unittest

from ui_source import SRC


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


if __name__ == "__main__":
    unittest.main()
