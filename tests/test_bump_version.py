"""tools/bump_version.py: beide Stellen gemeinsam, und nur wenn der Pull Request es nicht selbst getan hat."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import bump_version as bv  # noqa: E402


class BumpVersion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, line in (("dreame_local/config.yaml", 'name: x\nversion: "1.2.9"\n'),
                           ("dreame_local/app/main.py", 'import os\nVERSION = "1.2.9"\n'),
                           ("tools/bump_version.py", (ROOT / "tools/bump_version.py").read_text(encoding="utf-8"))):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(line, encoding="utf-8")
        self.git("init", "-q")
        self.commit()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                               *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def bump(self, *args):
        return subprocess.run([sys.executable, "tools/bump_version.py", *args], cwd=self.root, check=True,
                              capture_output=True, text=True).stdout.strip()

    def versions(self):
        return {bv.parse((self.root / n).read_text(encoding="utf-8"), p) for n, p in bv.FILES.items()}

    def test_parts(self):
        self.assertEqual(bv.bumped((1, 2, 9), "patch"), (1, 2, 10))
        self.assertEqual(bv.bumped((1, 2, 9), "minor"), (1, 3, 0))
        self.assertEqual(bv.bumped((1, 2, 9), "major"), (2, 0, 0))

    def test_unchanged_version_is_raised_in_both_files(self):
        self.assertEqual(self.bump("--since", "HEAD"), "1.2.10")
        self.assertEqual(self.versions(), {(1, 2, 10)})

    def test_version_raised_by_the_pull_request_stays(self):
        before = self.git("rev-parse", "HEAD")
        self.bump("minor")
        self.commit()
        self.assertEqual(self.bump("--since", before), "1.3.0")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_second_pull_request_with_the_same_number_gets_its_own(self):
        self.bump("minor")
        before = self.commit()
        self.commit()
        self.assertEqual(self.bump("--since", before), "1.3.1")

    def test_repository_versions_match(self):
        self.assertEqual(len({bv.parse((ROOT / n).read_text(encoding="utf-8"), p) for n, p in bv.FILES.items()}), 1)


if __name__ == "__main__":
    unittest.main()
