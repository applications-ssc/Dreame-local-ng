"""Taegliche Rotation und Aufbewahrung von api.log."""
import asyncio
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import apilog
from apilog import ApiLog

TODAY = date.today()


class RotationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.log = ApiLog(self.dir)

    def age(self, days):
        """api.log so datieren, als stamme der letzte Eintrag von vor `days` Tagen, 23:59:59."""
        ts = datetime.combine(TODAY - timedelta(days=days), datetime.max.time()).timestamp() - 1
        os.utime(self.log.path, (ts, ts))

    def archive(self, days):
        return self.dir / f"api_{(TODAY - timedelta(days=days)).isoformat()}.log"

    def test_same_day_stays_in_one_file(self):
        self.log.write({"n": 1})
        self.log.write({"n": 2})
        self.assertEqual([p.name for p in self.dir.iterdir()], ["api.log"])
        self.assertEqual(self.log.path.read_text(), '{"n": 1}\n{"n": 2}\n')

    def test_first_write_after_midnight_goes_to_new_file(self):
        self.log.write({"n": 1})
        self.age(1)
        self.log.write({"n": 2})
        self.assertEqual(self.archive(1).read_text(), '{"n": 1}\n')
        self.assertEqual(self.log.path.read_text(), '{"n": 2}\n')

    def test_downtime_uses_day_of_last_entry(self):
        self.log.write({"n": 1})
        self.age(4)
        self.log.rotate()
        self.assertTrue(self.archive(4).exists())
        self.assertEqual(self.log.path.read_text(), "")

    def test_existing_archive_is_extended_not_overwritten(self):
        self.archive(1).write_text("alt\n")
        self.log.write({"n": 1})
        self.age(1)
        self.log.rotate()
        self.assertEqual(self.archive(1).read_text(), 'alt\n{"n": 1}\n')

    def test_retention_and_foreign_files(self):
        for d in range(2, 41):
            self.archive(d).write_text("x")
        foreign = [self.dir / n for n in ("api_backup.log", "api_2020-99-99.log", "api_2020-01-01.log.gz")]
        for p in foreign:
            p.write_text("x")
        self.log.write({"n": 1})
        self.age(1)
        self.log.rotate()
        for d in range(1, 41):
            self.assertEqual(self.archive(d).exists(), d <= 30, d)
        self.assertTrue(all(p.exists() for p in foreign))

    def test_file_limit(self):
        for d in range(1, 31):
            self.archive(d).write_text("x")
        self.archive(-1).write_text("x")  # Datum in der Zukunft zaehlt mit
        self.log.cleanup(TODAY)
        left = list(self.dir.glob("api_*.log"))
        self.assertEqual(len(left), 30)
        self.assertFalse(self.archive(30).exists())

    def test_timer_rotates_at_midnight_without_requests(self):
        """run() schlaeft bis 00:00 und rotiert dann ohne API-Aufruf."""
        self.log.write({"n": 1})
        self.age(1)
        yesterday = TODAY - timedelta(days=1)
        clock = {"now": datetime.combine(yesterday, datetime.min.time()) + timedelta(hours=23, minutes=30)}
        sleeps = []

        class Day(date):
            @classmethod
            def today(cls):
                return clock["now"].date()

        async def sleep(sec):
            sleeps.append(sec)
            if len(sleeps) == 2:
                raise asyncio.CancelledError
            self.assertFalse(self.archive(1).exists())
            clock["now"] += timedelta(seconds=sec)

        with mock.patch.object(apilog, "date", Day), mock.patch.object(apilog.asyncio, "sleep", sleep), \
                mock.patch.object(apilog.time, "time", lambda: clock["now"].timestamp()):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(self.log.run())
        self.assertEqual(sleeps[0], 1800)
        self.assertEqual(self.archive(1).read_text(), '{"n": 1}\n')
        self.assertEqual(self.log.path.read_text(), "")


if __name__ == "__main__":
    unittest.main()
