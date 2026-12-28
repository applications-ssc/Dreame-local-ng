"""Reinigungsreihenfolge (cleanareaorder): Nutzlast nach HA-Trace und Drag-and-Drop in der Raumliste."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapactions

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text(encoding="utf-8")
# Reihenfolge aus dem HA-Trace des Nutzers (Raum-ID: Position)
INFO = {"cleanareaorder": [{str(i): n} for n, i in enumerate(
    [18, 14, 24, 19, 20, 13, 23, 11, 10, 9, 7, 1, 3, 2, 8, 25, 12], 1)]}


class OrderPayloadTests(unittest.TestCase):
    def test_order_ids(self):
        self.assertEqual(mapactions.order_ids(INFO)[:3], [18, 14, 24])
        self.assertEqual(mapactions.order_ids({}), [])

    def test_matches_ha_trace(self):
        new = [18, 14, 24, 19, 20, 13, 23, 11, 10, 9, 7, 1, 3, 2, 8, 12, 25]  # 12 und 25 getauscht (Trace)
        p = mapactions.build_order(INFO, new)
        self.assertEqual(p["cleanareaorder"][:2], [{"18": 1}, {"14": 2}])
        self.assertEqual(p["cleanareaorder"][-2:], [{"12": 16}, {"25": 17}])
        self.assertEqual(len(p["cleanareaorder"]), 17)

    def test_must_be_permutation(self):
        ids = mapactions.order_ids(INFO)
        for bad in (ids[:-1], ids + [99], ids[:-1] + [ids[0]], [], None):
            with self.assertRaises(ValueError):
                mapactions.build_order(INFO, bad)
        with self.assertRaises(ValueError):
            mapactions.build_order({}, [1])


class UiTests(unittest.TestCase):
    def test_drag_and_buttons(self):
        for s in ("function startOrderDrag(ev,li,id)", "function moveRoom(id,dir)", "action:'set_order'",
                  'elif action == "set_order"', "can-order", "gr.onpointerdown=e=>startOrderDrag(e,li,r.id)"):
            self.assertIn(s, SRC)

    def test_only_with_order_sort(self):
        self.assertIn("listEl.classList.toggle('can-order',sortKey==='order'&&!desc)", SRC)


if __name__ == "__main__":
    unittest.main()
