"""Zeitstempel-Archiv der Kartenslots; synthetische Daten."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from device import archive_upload, list_archive

DID = "synthetic-device"
UID = "synthetic-account"


class MapArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def upload(self, text, name=f"ali_dreame/{UID}/{DID}/9", now=1_000_000, keep=20):
        path = self.data / "uploads" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return archive_upload(self.data, name, path, keep=keep, now=now)

    def test_overwritten_slot_keeps_every_version(self):
        self.upload("map-a", now=1_000_000)
        self.upload("map-b", now=1_000_100)
        files = list_archive(self.data, DID, "9")
        self.assertEqual([f.read_text() for f in files], ["map-a", "map-b"])

    def test_identical_content_is_not_archived_twice(self):
        self.assertIsNotNone(self.upload("same", now=1_000_000))
        self.assertIsNone(self.upload("same", now=1_000_100))
        self.assertEqual(len(list_archive(self.data, DID, "9")), 1)

    def test_same_second_does_not_overwrite(self):
        self.upload("a", now=1_000_000)
        self.upload("b", now=1_000_000)
        self.assertEqual([f.read_text() for f in list_archive(self.data, DID, "9")], ["a", "b"])

    def test_old_content_returning_is_archived_again(self):
        self.upload("a", now=1_000_000)
        self.upload("b", now=1_000_100)
        self.assertIsNotNone(self.upload("a", now=1_000_200))
        self.assertEqual(len(list_archive(self.data, DID, "9")), 3)

    def test_retention_keeps_newest(self):
        for i in range(5):
            self.upload(f"m{i}", now=1_000_000 + i, keep=3)
        self.assertEqual([f.read_text() for f in list_archive(self.data, DID, "9")], ["m2", "m3", "m4"])
        self.assertEqual(len(list((self.data / "map_archive" / DID / "9").glob("*.sha256"))), 3)

    def test_slots_are_separate_and_layouts_share_archive(self):
        self.upload("idx", name=f"ali_dreame/{UID}/{DID}/8")
        self.upload("frame", name=f"ali_dreame/{DID}/9.frame")
        self.upload("without-uid", name=f"ali_dreame/{DID}/9", now=1_000_100)
        self.assertEqual(len(list_archive(self.data, DID, "8")), 1)
        self.assertEqual(len(list_archive(self.data, DID, "9.frame")), 1)
        self.assertEqual(len(list_archive(self.data, DID, "9")), 1)

    def test_non_map_uploads_and_bad_names_are_ignored(self):
        self.assertIsNone(self.upload("log", name=f"ali_dreame/2026/12/08/{UID}/{DID}_120000.log"))
        self.assertIsNone(self.upload("x", name=f"ali_dreame/{UID}/{DID}/notes.txt"))
        self.assertIsNone(self.upload("x", name=f"other/{UID}/{DID}/9"))
        self.assertFalse((self.data / "map_archive").exists())

    def test_keep_zero_disables_archive(self):
        self.assertIsNone(self.upload("a", keep=0))
        self.assertFalse((self.data / "map_archive").exists())


if __name__ == "__main__":
    unittest.main()
