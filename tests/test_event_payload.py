"""Diagnose-Ereignisse tragen die Nutzlast (maskiert, auf 4000 Zeichen begrenzt)."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
import events

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"


class PayloadTests(unittest.TestCase):
    def test_json_object_kept(self):
        self.assertEqual(events.payload('{"a":[1,2]}'), {"a": [1, 2]})
        self.assertEqual(events.payload({"siid": 6, "in": [{"piid": 4, "value": "{}"}]})["siid"], 6)

    def test_secrets_masked(self):
        p = events.payload('{"username":"u","password":"geheim","nested":{"access_token":"t"}}')
        self.assertEqual(p, {"username": "u", "password": "***", "nested": {"access_token": "***"}})
        self.assertEqual(events.payload("grant_type=password&password=x&user=u"),
                         {"grant_type": "password", "password": "***", "user": "u"})

    def test_empty_and_long(self):
        self.assertIsNone(events.payload(""))
        self.assertIsNone(events.payload(None))
        long = events.payload({"x": "a" * 5000})
        self.assertIsInstance(long, str)
        self.assertTrue(long.endswith(" …"))
        self.assertLessEqual(len(long), events.PAYLOAD_LIMIT + 2)
        self.assertEqual(events.payload("plain text"), "plain text")

    def test_events_keep_payload(self):
        events.clear()
        events.add("api", method="POST", path="/x", body=events.payload('{"a":1}'), status=200)
        e = events.all()[0]
        self.assertEqual(e["body"], {"a": 1})
        json.dumps(events.all())  # /api/diagnostics muss serialisierbar bleiben

    def test_sources_use_payload(self):
        dev = (APP / "device.py").read_text(encoding="utf-8")
        self.assertIn('events.add("command", did=self.did, method=method, id=rid, params=events.payload(params))', dev)
        self.assertIn('events.add("command_result", did=self.did, id=rid, result=events.payload(result))', dev)
        api = (APP / "api.py").read_text(encoding="utf-8")
        self.assertIn("masked = events.payload(body)", api)
        self.assertIn("query=events.payload(request.query_string)", api)


if __name__ == "__main__":
    unittest.main()
