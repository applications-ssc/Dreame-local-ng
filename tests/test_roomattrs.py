import base64, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import roomattrs  # noqa: E402


class RoomAttrsTest(unittest.TestCase):
    info = {
        "seg_inf": {
            "1": {"name": base64.b64encode("Schrankraum".encode()).decode(), "type": 0, "material": 2, "direction": 0},
            "10": {"name": base64.b64encode("WC".encode()).decode(), "material": 1, "direction": 0},
            "5": {"name": "WWR", "type": 0},
        },
        "cleanareaorder": [{"1": 11}, {"10": 12}],
    }

    def test_seg_inf_and_order(self):
        r = roomattrs.room_attributes(self.info)
        self.assertEqual(r[1]["name"], "Schrankraum")
        self.assertEqual(r[1]["floor"], "Fliese")
        self.assertEqual(r[10]["floor"], "Holz")
        self.assertEqual(r[10]["direction"], "horizontal")
        self.assertEqual(r[1]["order_map"], 11)
        self.assertIsNone(r[5]["floor"])
        self.assertEqual(r[5]["name"], "WWR")  # kein gueltiges Base64 -> Klartext

    def test_type_and_index(self):
        info = {"seg_inf": {"1": {"type": 4, "index": 2}, "2": {"type": 99}, "3": {}}}
        r = roomattrs.room_attributes(info)
        self.assertEqual((r[1]["type"], r[1]["type_name"], r[1]["index"]), (4, "Küche", 2))
        self.assertEqual((r[2]["type"], r[2]["type_name"]), (99, None))
        self.assertIsNone(r[3]["type"])
        self.assertIsNone(r[3]["type_name"])

    def test_cleanset_text_and_dict(self):
        text = '{"1":[1,3,1,10,2,546,0],"x":[1]}'
        for value in (text, {"1": [1, 3, 1, 10, 2, 546, 0]}):
            r = roomattrs.room_attributes(self.info, value)
            by = {s["key"]: s for s in r[1]["settings"]}
            self.assertEqual(by["order"]["value"], 10)
            self.assertTrue(by["order"]["sure"])
            self.assertFalse(by["suction"]["sure"])
            self.assertEqual(by["f"]["raw"], 546)
            self.assertEqual(by["f"]["parts"], {"route": 2, "water": 2, "effect": 2})
            self.assertEqual(by["f"]["value"], "Route 2 · Wasser 2 · Effekt 2")
            self.assertEqual(by["mode"]["value"], "Wischen und Saugen")
            self.assertEqual(by["mode"]["label"], "")
            self.assertTrue(by["mode"]["sure"])
            self.assertNotIn("g", by)  # Wischtemperatur nur mit Modellunterstuetzung

    def test_mop_temperature_optional(self):
        r = roomattrs.room_attributes(self.info, {"1": [1, 3, 1, 10, 0, 546, 1]}, mop_temperature=True)
        by = {s["key"]: s for s in r[1]["settings"]}
        self.assertEqual(by["g"]["label"], "Wischtemperatur")
        self.assertEqual(by["mode"]["value"], "Saugen")
        self.assertEqual(roomattrs.room_attributes(self.info, {"1": [1, 3, 1, 10, 7]})[1]["settings"][4]["value"], "Code 7")

    def test_robust(self):
        self.assertEqual(roomattrs.room_attributes({}), {})
        self.assertEqual(roomattrs.parse_cleanset("kaputt"), {})
        self.assertEqual(roomattrs.parse_cleanset(None), {})
        r = roomattrs.room_attributes({}, {"3": [1, 2]})
        self.assertEqual(len(r[3]["settings"]), 2)


if __name__ == "__main__":
    unittest.main()
