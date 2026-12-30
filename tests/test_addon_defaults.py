"""Vorgaben des HA-Add-ons duerfen gelernte Geraetedaten nicht uebersteuern."""
from pathlib import Path
import re
import unittest

CFG = (Path(__file__).resolve().parents[1] / "dreame_local" / "config.yaml").read_text(encoding="utf-8")


class AddonDefaultsTests(unittest.TestCase):
    def test_identity_options_are_empty(self):
        options = CFG.split("\noptions:\n", 1)[1].split("\nschema:\n", 1)[0]
        for key in ("device_did", "device_uid", "device_model"):
            with self.subTest(key=key):
                self.assertRegex(options, re.compile(rf'^  {key}: ""$', re.M))


if __name__ == "__main__":
    unittest.main()
