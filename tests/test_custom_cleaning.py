"""Individuelle Reinigung: Property, Feuchtigkeit 1..32, Raumwerte (customeClean), Bodenarten; synthetische Daten."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import mapactions
import roomattrs
from device import Device

R9540H = "mova.vacuum.r9540h"
OTHER = "dreame.vacuum.r2469a"
FRAME = '{"1":[1,3,1,10,2,546,0],"2":[2,16,2,11,1,2,0],"3":[0,5,3,12,0]}'


class DeviceTests(unittest.TestCase):
    def dev(self, model):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Device("synthetic-device", "uid", model, "eu", AsyncMock(), data_dir=Path(tmp.name))
        d.set_property = AsyncMock(return_value={"code": 0})
        return d

    def test_switch_written_to_4_26(self):
        d = self.dev(R9540H)
        for given, sent in ((True, 1), (False, 0), ("true", 1), (0, 0)):
            asyncio.run(d.set_named("CUSTOMIZED_CLEANING", given))
            d.set_property.assert_awaited_with("CUSTOMIZED_CLEANING", sent)
        with self.assertRaises(ValueError):
            asyncio.run(d.set_named("CUSTOMIZED_CLEANING", 5))

    def test_snapshot_switch_and_wetness(self):
        d = self.dev(R9540H)
        self.assertIsNone(d.snapshot()["customized_cleaning"])
        d.props["4.26"] = 1
        d.props["28.1"] = 12
        snap = d.snapshot()
        self.assertIs(snap["customized_cleaning"], True)
        self.assertEqual(snap["wetness"], 12)
        self.assertEqual(snap["water"], "medium")  # HA-Entitaet bleibt unveraendert

    def test_switch_blocked_with_cleangenius(self):
        d = self.dev(R9540H)
        d.auto_switch["SmartHost"] = 1
        self.assertFalse(d.snapshot()["customized_cleaning_available"])
        with self.assertRaises(ValueError):
            asyncio.run(d.set_named("CUSTOMIZED_CLEANING", True))
        d.auto_switch["SmartHost"] = 0
        self.assertTrue(d.snapshot()["customized_cleaning_available"])

    def test_wetness_slider_values(self):
        d = self.dev(R9540H)
        for level, vol in ((1, 1), (5, 1), (6, 2), (26, 2), (27, 3), (32, 3)):
            d.set_property.reset_mock()
            asyncio.run(d.set_named("WETNESS_LEVEL", level))
            self.assertEqual(d.set_property.await_args_list, [call("WETNESS_LEVEL", level), call("WATER_VOLUME", vol)])
        for bad in (0, 33, "x"):
            with self.assertRaises(ValueError):
                asyncio.run(d.set_named("WETNESS_LEVEL", bad))

    def test_no_wetness_on_other_models(self):
        self.assertIsNone(self.dev(OTHER).snapshot()["wetness"])


class CleansetTests(unittest.TestCase):
    def test_effective_wetness(self):
        self.assertEqual(roomattrs.effective_wetness([1, 3, 1, 10, 2, 546]), 16)   # Wasser-Halbbyte 2
        self.assertEqual(roomattrs.effective_wetness([1, 3, 1, 0, 2, 0x111]), 5)
        self.assertEqual(roomattrs.effective_wetness([1, 3, 1, 0, 2, 0x333]), 27)
        self.assertEqual(roomattrs.effective_wetness([1, 20, 1, 0, 2, 2]), 20)     # beide Halbbytes 0
        self.assertEqual(roomattrs.effective_wetness([0, 5, 3, 12, 0]), 5)
        self.assertIsNone(roomattrs.effective_wetness([]))

    def test_attrs_expose_wetness(self):
        a = roomattrs.room_attributes({"seg_inf": {"1": {}}}, FRAME)
        self.assertEqual(a[1]["wetness"], 16)
        self.assertEqual(a[3]["wetness"], 5)

    def test_unchanged_roundtrip_like_tasshack(self):
        p = mapactions.build_cleanset(FRAME, {})
        # [Raum, Saug, Feuchte, Wdh, Modus, Wischeinst.]; Reihenfolge (Position 3) wird nicht gesendet
        self.assertEqual(p, {"customeClean": [[1, 1, 16, 1, 2, 546], [2, 2, 16, 2, 1, 2], [3, 0, 5, 3, 0]]})
        # Reihenfolge wie im Frame, nicht nach ID (am HA-Trace belegt)
        q = mapactions.build_cleanset('{"18":[1,16,1,0,2,546],"14":[1,16,1,0,2,546],"19":[1,16,1,0,2,546]}', {})
        self.assertEqual([r[0] for r in q["customeClean"]], [18, 14, 19])

    def test_change_one_room(self):
        p = mapactions.build_cleanset(FRAME, {"1": {"suction": 3, "wetness": 20, "times": 2, "mode": 1}})
        # Wasser- und Effekt-Halbbyte der Wischeinstellung werden 0, die Route (2) bleibt
        self.assertEqual(p["customeClean"][0], [1, 3, 20, 2, 1, 2])
        self.assertEqual(p["customeClean"][1], [2, 2, 16, 2, 1, 2])
        json.dumps(p)

    def test_matches_ha_trace(self):
        """Werte aus dem HA-Trace (Raum-IDs und Zeilen vom Nutzer): gleiche Zeilen wie die HA-Integration."""
        frame = {"18": [1, 16, 1, 0, 2, 546], "13": [2, 16, 1, 0, 2, 2], "22": [1, 16, 1, 0, 2, 33], "12": [1, 16, 1, 0, 2, 546]}
        rows = lambda ch: {r[0]: r for r in mapactions.build_cleanset(frame, ch)["customeClean"]}
        self.assertEqual(rows({18: {"suction": 0}})[18], [18, 0, 16, 1, 2, 546])
        self.assertEqual(rows({12: {"wetness": 4}})[12], [12, 1, 4, 1, 2, 2])   # 546 -> 2
        self.assertEqual(rows({13: {"times": 2}})[13], [13, 2, 16, 2, 2, 2])
        self.assertEqual(rows({18: {"mode": 0}})[18][4], 0)
        self.assertEqual(rows({22: {}})[22], [22, 1, 16, 1, 2, 33])             # 33: Wasser 2 -> 16
        # Route nur im Modus Wischen; 546 -> 34 (Intensiv), 2 -> 3 (Tief), 2 -> 1 (Standard)
        self.assertEqual(rows({18: {"mode": 1, "route": 2}})[18], [18, 1, 16, 1, 1, 34])
        self.assertEqual(rows({13: {"mode": 1, "route": 3}})[13], [13, 2, 16, 1, 1, 3])
        self.assertEqual(rows({13: {"mode": 1, "route": 1}})[13], [13, 2, 16, 1, 1, 1])

    def test_route_rules(self):
        with self.assertRaises(ValueError):
            mapactions.build_cleanset(FRAME, {1: {"route": 2}})   # Modus 2 (Saugen und Wischen)
        with self.assertRaises(ValueError):
            mapactions.build_cleanset(FRAME, {1: {"mode": 1, "route": 4}})
        a = roomattrs.room_attributes({"seg_inf": {"1": {}}}, '{"1":[1,16,1,0,1,34]}')
        self.assertEqual(a[1]["route"], 2)

    def test_validation(self):
        for ch in ({"suction": 4}, {"suction": -1}, {"wetness": 0}, {"wetness": 33}, {"times": 4}, {"mode": 3}, {"times": "x"}):
            with self.assertRaises(ValueError):
                mapactions.build_cleanset(FRAME, {1: ch})
        with self.assertRaises(ValueError):
            mapactions.build_cleanset(FRAME, {9: {"times": 1}})
        with self.assertRaises(ValueError):
            mapactions.build_cleanset(None, {})
        with self.assertRaises(ValueError):
            mapactions.build_cleanset('{"1":[1,3]}', {})


class FloorTests(unittest.TestCase):
    def pl(self, **kw):
        return mapactions.build_map_payload("set_floor", id=4, map_id=7, **kw)

    def test_wood_and_tile_unchanged(self):
        self.assertEqual(self.pl(material=1, direction=1), {"nsm": {"4": {"material": 1, "direction": 1}}, "mapid": 7})
        self.assertEqual(self.pl(material=2, direction=0), {"nsm": {"4": {"material": 2, "direction": 0}}, "mapid": 7})

    def test_none_and_carpets_follow_tasshack(self):
        self.assertEqual(self.pl(material=0), {"nsm": {"4": {"material": 0}}, "mapid": 7})
        self.assertEqual(self.pl(material=5, old_material=2),
                         {"nsm": {"4": {"material": 7}}, "carpetmaterial": {"roomcpt": [[4, 5]]}, "mapid": 7})
        self.assertEqual(self.pl(material=6, old_material=1)["carpetmaterial"], {"roomcpt": [[4, 6]]})
        self.assertEqual(self.pl(material=7, old_material=5),
                         {"nsm": {"4": {"material": 6}}, "carpetmaterial": {"roomcpt": [[4, 7]]}, "mapid": 7})
        self.assertEqual(self.pl(material=7, old_material=2), {"nsm": {"4": {"material": 7}}, "mapid": 7})
        self.assertEqual(self.pl(material=5, old_material=5), {"nsm": {"4": {"material": 5}}, "mapid": 7})

    def test_invalid(self):
        for kw in ({"material": 3}, {"material": 1, "direction": 2}, {"material": "x"}):
            with self.assertRaises(ValueError):
                self.pl(**kw)

    def test_names(self):
        self.assertEqual(roomattrs.MATERIAL[1], "Holz")
        self.assertEqual(roomattrs.MATERIAL[2], "Fliese")


if __name__ == "__main__":
    unittest.main()
