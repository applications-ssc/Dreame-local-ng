"""Modellspezifische Modus-/Wasser-Codierung (mova.vacuum.r9540h); synthetische Daten."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from device import Device, wetness_name

R9540H = "mova.vacuum.r9540h"
OTHER = "dreame.vacuum.r2469a"


class ModelQuirkTests(unittest.TestCase):
    def dev(self, model):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Device("synthetic-device", "uid", model, "eu", AsyncMock(), data_dir=Path(tmp.name))
        d.set_property = AsyncMock(return_value={"code": 0})
        return d

    # -- Modus: Dreame-UI <-> Tasshack (Werte wie Tasshack bei Mop-Lifting)
    def test_r9540h_mode_values_follow_tasshack(self):
        d = self.dev(R9540H)
        for value, name in ((0, "sweeping_and_mopping"), (1, "mopping"), (2, "sweeping"), (3, "mopping_after_sweeping")):
            d.props["4.23"] = value
            self.assertEqual(d.snapshot()["mode"], name)

    def test_r9540h_mode_is_written_with_model_value(self):
        d = self.dev(R9540H)
        for name, value in (("sweeping", 2), ("sweeping_and_mopping", 0), ("mopping", 1), ("mopping_after_sweeping", 3)):
            asyncio.run(d.set_named("CLEANING_MODE", name))
            d.set_property.assert_awaited_with("CLEANING_MODE", value)

    def test_other_models_keep_default_mode_table(self):
        d = self.dev(OTHER)
        d.props["4.23"] = 0
        self.assertEqual(d.snapshot()["mode"], "sweeping")
        asyncio.run(d.set_named("CLEANING_MODE", "sweeping_and_mopping"))
        d.set_property.assert_awaited_with("CLEANING_MODE", 2)

    # -- Wasser
    def test_wetness_thresholds_follow_tasshack(self):
        for value, name in ((1, "low"), (5, "low"), (6, "medium"), (16, "medium"), (26, "medium"),
                            (27, "high"), (32, "high"), (0, None), (None, None), ("x", None)):
            self.assertEqual(wetness_name(value), name, value)

    def test_r9540h_water_read_from_wetness_level(self):
        d = self.dev(R9540H)
        for value, name in ((5, "low"), (16, "medium"), (27, "high")):
            d.props["28.1"] = value
            self.assertEqual(d.snapshot()["water"], name)

    def test_r9540h_water_falls_back_to_water_volume(self):
        d = self.dev(R9540H)
        d.props["4.5"] = 2
        self.assertEqual(d.snapshot()["water"], "medium")

    def test_r9540h_water_is_written_as_wetness_and_volume(self):
        d = self.dev(R9540H)
        asyncio.run(d.set_named("WATER_VOLUME", "high"))
        self.assertEqual([c.args for c in d.set_property.await_args_list],
                         [("WETNESS_LEVEL", 27), ("WATER_VOLUME", 3)])

    def test_other_models_water_unchanged(self):
        d = self.dev(OTHER)
        d.props["4.5"] = 3
        d.props["28.1"] = 5          # wird ignoriert
        self.assertEqual(d.snapshot()["water"], "high")
        asyncio.run(d.set_named("WATER_VOLUME", "low"))
        d.set_property.assert_awaited_once_with("WATER_VOLUME", 1)

    # -- CleanGenius (Tasshack: SmartHost in AUTO_SWITCH_SETTINGS, CLEANGENIUS_MODE 28.5)
    def test_cleangenius_read_from_auto_switch_settings(self):
        d = self.dev(R9540H)
        self.assertIsNone(d.snapshot()["cleangenius"])
        self.assertTrue(d.snapshot()["cleangenius_available"])
        msg = {"data": {"method": "properties_changed",
                        "params": [{"siid": 4, "piid": 50, "value": '{"k":"SmartHost","v":2}'}]}}
        asyncio.run(d._handle_status(json.dumps(msg).encode()))
        self.assertEqual(d.snapshot()["cleangenius"], "deep_cleaning")
        d.props["28.5"] = 3
        self.assertEqual(d.snapshot()["cleangenius_mode"], "mop_after_vacuum")

    def test_cleangenius_is_written_as_tasshack_json(self):
        d = self.dev(R9540H)
        for name, v in (("off", 0), ("routine_cleaning", 1), ("deep_cleaning", 2)):
            asyncio.run(d.set_named("CLEANGENIUS", name))
            d.set_property.assert_awaited_with("AUTO_SWITCH_SETTINGS", '{"k":"SmartHost","v":%d}' % v)
            self.assertEqual(d.snapshot()["cleangenius"], name)
        with self.assertRaises(ValueError):
            asyncio.run(d.set_named("CLEANGENIUS", "bogus"))

    def test_cleangenius_mode_is_written(self):
        d = self.dev(R9540H)
        asyncio.run(d.set_named("CLEANGENIUS_MODE", "mop_after_vacuum"))
        d.set_property.assert_awaited_with("CLEANGENIUS_MODE", 3)

    def test_parse_auto_switch(self):
        from device import parse_auto_switch
        self.assertEqual(parse_auto_switch('{"k":"SmartHost","v":1}'), {"SmartHost": 1})
        self.assertEqual(parse_auto_switch([{"k": "a", "v": 0}]), {"a": 0})
        self.assertEqual(parse_auto_switch("kaputt"), {})


if __name__ == "__main__":
    unittest.main()
