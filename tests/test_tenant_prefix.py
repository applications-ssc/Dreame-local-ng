"""Tenant prefix handling for download paths (Dreame 000000, MOVA 000002)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from device import strip_tenant_prefix


class TenantPrefixTests(unittest.TestCase):
    def test_dreame_tenant(self):
        self.assertEqual(strip_tenant_prefix("iot/tmp/000000/ali_dreame/u/d/0"), "ali_dreame/u/d/0")

    def test_mova_tenant(self):
        self.assertEqual(strip_tenant_prefix("iot/tmp/000002/ali_dreame/u/d/0"), "ali_dreame/u/d/0")

    def test_no_prefix_untouched(self):
        self.assertEqual(strip_tenant_prefix("ali_dreame/u/d/0"), "ali_dreame/u/d/0")

    def test_other_prefix_untouched(self):
        self.assertEqual(strip_tenant_prefix("iot/tmp/abc/x"), "iot/tmp/abc/x")


if __name__ == "__main__":
    unittest.main()
