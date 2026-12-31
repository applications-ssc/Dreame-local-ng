"""Schnittstelle zwischen Server und Web-UI: Auslieferung, Seitenpfade, Fehlercodes und Bezeichnungen."""
import json
from pathlib import Path
import re
import string
import sys
import tempfile
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1] / "dreame_local"
sys.path.insert(0, str(ROOT / "app"))
from device import ERROR_LANGUAGES, Device
import mapactions
from models import DEFAULT_MODE_OPTIONS
from problem import Problem, RobotOffline, RobotRejected, RobotTimeout, failure, invalid
import roomattrs
import webui
from web import Web

UI = ROOT / "frontend" / "src"
LOCALES = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (UI / "locales").glob("*.json")}


def source(name: str) -> str:
    return (UI / name).read_text(encoding="utf-8")


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, value in (("ROOT", self.root / "webui"), ("STATIC", self.root / "webui" / "static")):
            patcher = patch.object(webui, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def build(self):
        webui.STATIC.mkdir(parents=True)
        (webui.ROOT / "index.html").write_text("<!doctype html><title>UI</title>", encoding="utf-8")
        (webui.STATIC / "index-abc.js").write_text("export {}", encoding="utf-8")

    def client(self):
        dev = Device("1", "u", "m", "eu", None, data_dir=self.root)
        return TestClient(TestServer(Web(dev, data_dir=self.root).app))

    async def test_every_page_gets_the_same_uncached_document(self):
        self.build()
        async with self.client() as client:
            for path in webui.PATHS:
                res = await client.get(path)
                self.assertEqual((res.status, res.content_type), (200, "text/html"), path)
                self.assertEqual(res.headers["Cache-Control"], "no-store, max-age=0")
                self.assertIn("<title>UI</title>", await res.text())
            self.assertEqual((await client.get("/unbekannt")).status, 404)

    async def test_hashed_files_stay_cached_and_contained(self):
        self.build()
        async with self.client() as client:
            res = await client.get("/static/index-abc.js")
            self.assertEqual(res.status, 200)
            # Module laedt der Browser nur mit JavaScript-Typ
            self.assertIn(res.content_type, ("text/javascript", "application/javascript"))
            self.assertIn("immutable", res.headers["Cache-Control"])
            missing = await client.get("/static/index-alt.js")
            self.assertEqual(missing.status, 404)
            self.assertNotIn("immutable", missing.headers.get("Cache-Control", ""))
            for path in ("/static/", "/static/%2e%2e/index.html", "/static/..%2f..%2fweb.py"):
                self.assertIn((await client.get(path)).status, (403, 404), path)

    async def test_missing_build_is_explained_and_api_keeps_working(self):
        with self.assertLogs(level="ERROR"):
            client = self.client()
        async with client:
            res = await client.get("/")
            self.assertEqual(res.status, 503)
            self.assertIn("npm run build", await res.text())
            self.assertEqual((await client.get("/api/state")).status, 200)


class ContractTests(unittest.TestCase):
    def test_paths_match_router(self):
        self.assertEqual(tuple(re.findall(r"^    path: '([^']+)'", source("router/index.ts"), re.M)), webui.PATHS)

    def test_error_names_come_in_every_language(self):
        self.assertEqual(set(ERROR_LANGUAGES), set(LOCALES))

    def test_every_problem_code_is_translated_with_its_params(self):
        used = {}
        for path in (ROOT / "app").glob("*.py"):
            text = path.read_text(encoding="utf-8")
            for match in re.finditer(r'Problem\("(\w+)"', text):
                depth, end = 0, match.start() + len("Problem")
                while True:
                    depth += {"(": 1, ")": -1}.get(text[end], 0)
                    end += 1
                    if depth == 0:
                        break
                call = text[match.start():end]
                used.setdefault(match[1], []).append(set(re.findall(r"[(,]\s*(\w+)=", call)))
        for problem in (RobotOffline(), RobotTimeout("get"), RobotRejected("x", 1), invalid("f", "x")):
            used.setdefault(problem.code, []).append(set(problem.params))
        self.assertGreater(len(used), 25)
        for language, texts in LOCALES.items():
            for code, calls in used.items():
                self.assertIn(code, texts["error"], (language, code))
                wanted = {field for _, field, _, _ in string.Formatter().parse(texts["error"][code]) if field}
                for params in calls:
                    self.assertLessEqual(wanted, params, (language, code))

    def test_labels_cover_what_the_robot_reports(self):
        mapping = json.loads((ROOT / "app" / "mapping.json").read_text(encoding="utf-8"))
        want = {
            "state": set(mapping["state"]),
            "suction": {n.lower() for n, v in mapping["suction"].items() if v >= 0},
            "water": {n.lower() for n, v in mapping["water"].items() if v >= 0},
            "mode": {*DEFAULT_MODE_OPTIONS, "mopping_after_sweeping"},
            "roomType": {str(code) for code in roomattrs.SEGMENT_TYPES},
        }
        for language, texts in LOCALES.items():
            for group, names in want.items():
                self.assertEqual(names - set(texts["enum"][group]), set(), (language, group))

    def test_every_room_type_has_an_icon(self):
        icons = source("assets/icons.svg")
        self.assertEqual([code for code in roomattrs.SEGMENT_TYPES if f'id="i-rt-{code}"' not in icons], [])

    def test_choices_are_accepted_by_the_server(self):
        rooms = source("lib/rooms.ts")
        floors = re.findall(r"'(\d)_(\d)'", re.search(r"FLOORS = \[(.*?)\]", rooms)[1])
        self.assertEqual(len(floors), 7)
        for material, direction in floors:
            mapactions.build_map_payload("set_floor", id=1, material=int(material), direction=int(direction), map_id=7)
        rotations = re.search(r"ROTATIONS = \[(.*?)\]", rooms)[1]
        self.assertEqual(tuple(map(int, rotations.split(","))), mapactions.ROTATIONS)


class ProblemTests(unittest.TestCase):
    def test_failure_names_code_params_and_text(self):
        self.assertEqual(failure(Problem("x", "Text", n=1), result=2),
                         {"ok": False, "error": "Text", "code": "x", "params": {"n": 1}, "result": 2})

    def test_unknown_exceptions_keep_only_their_text(self):
        self.assertEqual(failure(RuntimeError("weg")), {"ok": False, "error": "weg"})

    def test_robot_problems_keep_their_builtin_types(self):
        self.assertIsInstance(RobotOffline(), RuntimeError)
        self.assertIsInstance(RobotTimeout("get"), TimeoutError)
        self.assertIsInstance(invalid("f", "x"), ValueError)


if __name__ == "__main__":
    unittest.main()
