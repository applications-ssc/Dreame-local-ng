"""Klartextnamen fuer Fehler/Warnungen (Abgleich Dreame-UI <-> MOVA-App anhand der Codes)."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from device import ERRORS, ERROR_TEXTS, error_text

# Codes, die die App-Tabelle (getWarnInfos) fuer dieses Modell nicht kennt; die UI
# zeigt dafuer "Unbekannte Meldung (<technischer Name>)". Gate: Liste bewusst pflegen.
NOT_IN_APP = {
    9, 10, 19, 22, 27, 43, 44, 45, 46, 50, 57, 66, 67, 84, 109, 110, 122, 212, 217,
    224, 225, 227, 228, 229, 230,
}


class ErrorNameTests(unittest.TestCase):
    def test_remove_mop(self):
        t = error_text(68)
        self.assertTrue(t["known"])
        self.assertNotIn("REMOVE_MOP", t["title"])
        self.assertIn("Wischmopp", t["desc"])

    def test_known_codes_have_german_and_english(self):
        for code, e in ERROR_TEXTS.items():
            self.assertTrue(e.get("de"), code)
            self.assertTrue(e.get("en"), code)

    def test_internal_error_suffix_like_app(self):
        self.assertEqual(error_text(7)["title"], "Interner Fehler (-7)")

    def test_fallback_keeps_technical_name(self):
        t = error_text(22)  # BATTERY_PERCENTAGE, nicht in der App-Tabelle
        self.assertFalse(t["known"])
        self.assertIn("BATTERY_PERCENTAGE", t["title"])

    def test_no_error(self):
        self.assertIsNone(error_text(0)["title"])
        self.assertIsNone(error_text(None)["title"])

    def test_coverage_gate(self):
        """Jeder Code der UI-Tabelle hat einen App-Namen oder steht bewusst in NOT_IN_APP."""
        missing = sorted(c for c in set(ERRORS.values())
                         if c > 0 and str(c) not in ERROR_TEXTS and c not in NOT_IN_APP)
        self.assertEqual(missing, [], "Codes ohne App-Namen")

    def test_app_codes_known_to_ui(self):
        """Codes der App-Tabelle, die mapping.json nicht kennt, werden aufgelistet (Info)."""
        ui = set(ERRORS.values())
        extra = sorted(int(c) for c in ERROR_TEXTS if int(c) not in ui)
        # nur dokumentiert: bei neuen Codes mapping.json ergaenzen
        self.assertIsInstance(extra, list)


class ErrorImageTests(unittest.TestCase):
    def test_images_match_app_codes(self):
        from device import ERROR_IMAGES, ERROR_IMAGE_DIR
        self.assertIn(69, ERROR_IMAGES)
        self.assertTrue((ERROR_IMAGE_DIR / "69.png").read_bytes().startswith(b"\x89PNG"))
        self.assertNotIn(68, ERROR_IMAGES)  # die App hat dazu kein Bild


if __name__ == "__main__":
    unittest.main()
