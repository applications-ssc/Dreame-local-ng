"""Raumtyp setzen: nsr in der Repo-Form (Name + Typ + Index), Auswahl im Raum-Chip."""
import base64
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapactions as ma
import roomattrs

SRC = (Path(__file__).resolve().parents[1] / "dreame_local" / "app" / "web.py").read_text()
B64 = base64.b64encode("Küche".encode()).decode()


class RoomTypeTests(unittest.TestCase):
    def test_payload_keeps_name_and_index(self):
        p = ma.build_map_payload("set_room_type", id=3, type=4, index=2, name=B64, map_id=15)
        self.assertEqual(p, {"nsr": {"3": {"name": B64, "type": 4, "index": 2}}, "mapid": 15})

    def test_plain_name_is_encoded_valid_b64_kept(self):
        self.assertEqual(ma.name_b64(B64), B64)
        self.assertEqual(ma.name_b64("WWR"), base64.b64encode(b"WWR").decode())
        self.assertEqual(ma.name_b64(""), "")
        self.assertEqual(ma.name_b64(None), "")

    def test_invalid_input(self):
        for kw in ({"type": 16}, {"type": -1}, {"type": "x"}, {"index": -1}, {"name": ""}, {"id": 0}):
            args = dict(id=3, type=4, index=0, name=B64, map_id=15)
            args.update(kw)
            with self.assertRaises(ValueError):
                ma.build_map_payload("set_room_type", **args)

    def test_all_known_types_accepted(self):
        for code in roomattrs.SEGMENT_TYPES:
            ma.build_map_payload("set_room_type", id=1, type=code, index=0, name=B64, map_id=1)

    def test_ui_wiring(self):
        self.assertIn("function typeSelect(r,name)", SRC)
        self.assertNotIn("chip('Typ'", SRC)
        self.assertIn("action:'set_room_type',id:r.id,type:v", SRC)
        self.assertIn("'set_floor','set_room_type'", SRC)
        self.assertIn('elif action == "set_room_type":', SRC)

    def test_icons_for_every_type_and_label_changes(self):
        for code in roomattrs.SEGMENT_TYPES:
            self.assertIn('"rt-%d":' % code, SRC)
        self.assertEqual(roomattrs.SEGMENT_TYPES[6], "Badezimmer / WC")
        self.assertNotIn("'Typ · '", SRC)
        self.assertEqual(dict((k, l) for k, l, _ in roomattrs.CLEANSET_FIELDS)["water"], "Wischfeuchtigkeit")

    def test_attribute_order_in_list(self):
        # Typ, Bodenbelag, dann Reinigungsart, Saugstufe, Wischfeuchtigkeit (Wischeffekt folgt in der Liste)
        self.assertLess(SRC.index("typeSelect(r,name);d.append(ts)"), SRC.index("floorSelect(r,name);d.append(fs)"))
        self.assertLess(SRC.index("timesSelect(r,name,tm,tmSet));\n      for(const k of ['mode','suction','water'])d.append(paramSelect(k,r,name))"), SRC.index("if(rest.length)"))

    def test_room_button_has_no_check_mark(self):
        self.assertNotIn("class=\"ic chk\"", SRC)
        self.assertNotIn(".rbtn .chk", SRC)
        self.assertIn("grid-template-columns:auto 1fr auto;", SRC)


if __name__ == "__main__":
    unittest.main()
