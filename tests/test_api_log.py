"""api.log darf keine Zugangsdaten enthalten."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from api import DreameApi
from device import Device


class ApiLogTests(unittest.TestCase):
    def test_login_is_masked_and_other_bodies_stay_readable(self):
        async def run(data):
            dev = Device("123", "u", "dreame.vacuum.r2469a", "eu", publish=None, upload_base="", data_dir=data)
            async with TestClient(TestServer(DreameApi(dev, 0, "", "", data).app)) as c:
                form = {"grant_type": "password", "username": "nutzer", "password": "geheim123"}
                self.assertEqual((await c.post("/dreame-auth/oauth/token", data=form)).status, 200)
                await c.post("/dreame-user-iot/iotuserbind/device/info", json={"did": "123"})
                await c.post("/dreame-user-iot/iotuserbind/device/listV2")

        with tempfile.TemporaryDirectory() as tmp:
            asyncio.run(run(Path(tmp)))
            text = (Path(tmp) / "api.log").read_text(encoding="utf-8")
        self.assertNotIn("geheim123", text)
        login, info, empty = [json.loads(line)["body"] for line in text.splitlines()]
        self.assertEqual(json.loads(login)["username"], "nutzer")
        self.assertEqual(json.loads(info), {"did": "123"})
        self.assertEqual(empty, "")


if __name__ == "__main__":
    unittest.main()
