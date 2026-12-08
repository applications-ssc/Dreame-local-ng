import bz2, io, sys, tarfile, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import backups  # noqa: E402


def make_tar(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name, data in members.items():
            i = tarfile.TarInfo(name); i.size = len(data); t.addfile(i, io.BytesIO(data))
    return bz2.compress(buf.getvalue())


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        f = self.d / "map_archive" / "did1" / "100"; f.mkdir(parents=True)
        (f / "20261207T235836Z_00.bin").write_bytes(make_tar({
            "15/map_status.json": b"{}", "divide/15/slam_map_ori.png": b"PNG1",
            "divide/15/segmented_map_color.png": b"PNG2", "divide/15/x.json": b"{}"}))
        (f / "kaputt_00.bin").write_bytes(b"x")
        (self.d / "map_archive" / "did1" / "9").mkdir()

    def test_list(self):
        r = backups.list_backups(self.d, "did1")
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["time"], "2026-12-07T23:58:36Z")
        self.assertEqual(r[0]["map_ids"], ["15"])
        self.assertEqual(r[0]["images"][0], "divide/15/segmented_map_color.png")

    def test_read(self):
        args = (self.d, "did1", "100", "20261207T235836Z_00.bin")
        self.assertEqual(backups.read_image(*args, "divide/15/slam_map_ori.png"), b"PNG1")
        self.assertIsNone(backups.read_image(*args, "divide/15/x.json"))
        self.assertIsNone(backups.read_image(*args, "../etc/passwd.png"))
        self.assertIsNone(backups.read_image(self.d, "did1", "9", args[3], "a.png"))
        self.assertIsNone(backups.read_image(self.d, "did1", "100", "../x.bin", "a.png"))

    def test_empty(self):
        self.assertEqual(backups.list_backups(self.d, "nope"), [])


if __name__ == "__main__":
    unittest.main()
