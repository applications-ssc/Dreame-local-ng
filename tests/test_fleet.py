"""Mehrere Roboter (B7): jeder hat eigenen Zustand, eigene Dateien, Befehle und HA-Entitaeten."""
import asyncio
import json
from pathlib import Path
import ssl
import sys
import tempfile
import unittest

import aiohttp
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dreame_local" / "app"))
from api import DreameApi
from device import Device, load_identity
from fleet import MAX_ROBOTS, Fleet, saved_dids
import ha
from mapblob import MapFrame
from models import profile
from test_broker import Client
from test_map_layer import frame, write_list
import test_process
from ui_source import run_module
from web import Web

A, B = "1001", "1002"
MODEL_A, MODEL_B = "dreame.vacuum.r2469a", "mova.vacuum.r9540h"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def device(self, did, model=MODEL_A, extra=False):
        sent = []

        async def publish(topic, payload):
            sent.append((topic, json.loads(payload)))
            return 1

        dev = Device(did, "u", model, "eu", publish, data_dir=self.data,
                     state_dir=self.data / "devices" / did if extra else None)
        dev.sent = sent
        return dev

    def pair(self):
        fleet = Fleet(self.device(A))
        fleet.add(self.device(B, MODEL_B, extra=True))
        return fleet


class RegistryTests(Base):
    def test_first_connection_names_the_unknown_robot_the_second_is_new(self):
        fleet = Fleet(self.device("unknown"), create=lambda did: self.device(did, "", extra=True))
        self.assertIs(fleet.connect(A), fleet.default)
        self.assertEqual(fleet.default.did, A)
        other = fleet.connect(B)
        self.assertIsNot(other, fleet.default)
        self.assertEqual((fleet.default.did, other.did, len(fleet)), (A, B, 2))
        self.assertIs(fleet.connect(B), other)

    def test_ids_from_the_network_never_become_paths(self):
        fleet = Fleet(self.device(A), create=lambda did: self.fail(did))
        for did in ("", ".", "..", "../x", "a/b", "a b", "+", "#", "x" * 65, "unknown", "1\n"):
            with self.subTest(did=did):
                self.assertIsNone(fleet.connect(did))
                self.assertIsNone(fleet.by_topic(f"/status/{did}/u/m/eu/"))

    def test_number_of_robots_is_limited(self):
        fleet = Fleet(self.device(A), create=lambda did: self.device(did, "", extra=True))
        with self.assertLogs("fleet", "WARNING"):
            for i in range(MAX_ROBOTS + 3):
                fleet.connect(f"x{i}")
        self.assertEqual(len(fleet), MAX_ROBOTS)

    def test_topics_select_the_robot(self):
        fleet = self.pair()
        self.assertEqual([fleet.by_topic(t) and fleet.by_topic(t).did for t in (
            f"/status/{A}/u/m/eu/", f"/recv/{B}/u/m/eu/", f"/w/{B}/", "/status/9/u/m/eu/", "x", "")], [A, B, B, None, None, None])

    def test_only_real_robots_are_remembered(self):
        dev = self.device(B, "", extra=True)
        dev.save_identity()  # nur CONNECT, noch keine Nachricht
        self.assertEqual(saved_dids(self.data), [])
        asyncio.run(dev.on_message(f"/status/{B}/u2/{MODEL_B}/us/", b'{"data":{"method":"props","params":{}}}'))
        self.assertEqual(saved_dids(self.data), [B])
        self.assertEqual(load_identity(self.data / "devices" / B), {"did": B, "uid": "u2", "model": MODEL_B, "region": "us"})

    def test_state_files_are_separate_and_the_first_robot_keeps_its_place(self):
        first, second = self.pair()
        for dev, seg in ((first, "S1,1"), (second, "S2,2")):
            dev.add_map_path(seg)
            dev.save_identity()
        self.assertEqual((self.data / "map_path.txt").read_text(), "S1,1")
        self.assertEqual((self.data / "devices" / B / "map_path.txt").read_text(), "S2,2")
        second.clear_map_path()
        self.assertEqual((first.map_path, self.device(A).map_path, self.device(B, extra=True).map_path), ("S1,1", "S1,1", ""))
        web = Web(Fleet.of(first), data_dir=self.data)
        web.fleet.add(second)
        web.robot(B).maps.save_room_name(1, "Bad")
        self.assertEqual((web.robot(A).maps._room_names(), web.robot(B).maps._room_names()), ({}, {"1": "Bad"}))


class ProfileTests(unittest.TestCase):
    def test_known_and_unknown_models(self):
        self.assertTrue(profile(MODEL_B).wetness and profile(MODEL_B).cleangenius)
        self.assertEqual(profile(MODEL_B).mode_values["SWEEPING"], 2)
        for model in (MODEL_A, "", "neu.vacuum.x"):
            p = profile(model)
            self.assertFalse(p.wetness or p.cleangenius or p.extra_modes)
            self.assertTrue(p.mode_values and all(v >= 0 for v in p.mode_values.values()))


class HaTests(Base):
    def test_entities_do_not_collide_and_wait_for_the_model(self):
        first, second = (ha.HaBridge(d, {"device_name": "Robi"}) for d in self.pair())
        self.assertEqual((first.name, second.name), ("Robi", f"Robi {B}"))
        self.assertNotEqual(first._device_block()["identifiers"], second._device_block()["identifiers"])
        nameless = ha.HaBridge(self.device(B, "", extra=True), {})
        nameless.start()
        self.assertIsNone(nameless.client)


class HttpTests(unittest.IsolatedAsyncioTestCase, Base):
    def setUp(self):
        Base.setUp(self)
        self.fleet = self.pair()
        self.a, self.b = self.fleet

    async def client(self, app):
        client = TestClient(TestServer(app))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        return client

    async def test_tasshack_api(self):
        c = await self.client(DreameApi(self.fleet, 0, "", "", self.data, mac="AA:BB:CC:DD:EE:FF").app)

        async def post(path, body=None):
            res = await c.post(path, json=body) if body is not None else await c.post(path)
            return await res.json()

        iot = "/dreame-user-iot/"
        page = (await post(iot + "iotuserbind/device/listV2"))["data"]["page"]
        self.assertEqual([(r["did"], r["model"], r["name"]) for r in page["records"]],
                         [(1001, MODEL_A, "Dreame"), (1002, MODEL_B, "Dreame 1002")])
        macs = [r["mac"] for r in page["records"]]
        self.assertEqual(macs[0], "AA:BB:CC:DD:EE:FF")
        self.assertRegex(macs[1], r"^02(:[0-9A-F]{2}){5}$")
        self.assertEqual((await post(iot + "iotuserbind/device/info", {"did": B}))["data"]["did"], 1002)
        self.a.props["3.1"], self.b.props["3.1"] = 11, 22
        for did, want in ((A, 11), (B, 22), (1002, 22)):
            self.assertEqual((await post(iot + "iotstatus/props", {"did": did, "keys": "3.1"}))["data"][0]["value"], want)
        write_list(self.a.upload_root(), [24], curr=24)
        write_list(self.b.upload_root(), [31], curr=31)
        for did in (A, B):
            blob = (await post(iot + "iotstatus/getDeviceData", {"did": did, "siid": 6, "piid": 1}))["data"]["list"][0]["value"]
            self.assertEqual(MapFrame.parse(json.loads(blob)[0]).map_id, 24 if did == A else 31)
            url = (await post(iot + "iotfile/getDownloadUrl", {"did": did, "filename": ""}))["data"]
            self.assertIn(f"/ali_dreame/u/{did}/9?", url)

    async def test_commands_reach_only_the_named_robot(self):
        c = await self.client(DreameApi(self.fleet, 0, "", "", self.data).app)

        async def answer(topic, payload):
            self.b.sent.append(topic)
            msg = json.loads(payload)
            asyncio.get_running_loop().call_soon(self.b._pending[msg["id"]].set_result, {"code": 0})
            return 1

        self.b._publish = answer
        body = {"id": 5, "data": {"method": "action", "params": {"siid": 3, "aiid": 1}}}
        res = await (await c.post("/dreame-iot-com-10000/device/sendCommand", json={"did": B, **body})).json()
        self.assertTrue(res["success"])
        self.assertEqual((self.a.sent, self.b.sent), ([], [f"/ctrl/{B}/"]))
        for wrong in ({}, {"did": "77"}):
            res = await (await c.post("/dreame-iot-com-10000/device/sendCommand", json={**wrong, **body})).json()
            self.assertFalse(res["success"])
        self.assertEqual((self.a.sent, len(self.b.sent)), ([], 1))

    async def test_single_robot_accepts_requests_without_or_with_other_id(self):
        c = await self.client(DreameApi(self.a, 0, "", "", self.data).app)
        self.a.props["3.1"] = 11
        for body in ({}, {"did": "77"}):
            res = await (await c.post("/dreame-user-iot/iotstatus/props", json={**body, "keys": "3.1"})).json()
            self.assertEqual(res["data"][0]["value"], 11)

    async def test_web_api(self):
        web = Web(self.fleet, data_dir=self.data, clients_fn=lambda: [{"client_id": f"device_{B}"}])
        c = await self.client(web.app)
        state = await (await c.get("/api/state")).json()
        self.assertEqual((state["did"], state["online"]), (A, False))
        self.assertEqual([(r["did"], r["online"]) for r in state["robots"]], [(A, False), (B, True)])
        state = await (await c.get(f"/api/state?did={B}")).json()
        self.assertEqual((state["did"], state["online"], state["model"]), (B, True, MODEL_B))
        write_list(self.a.upload_root(), [24], curr=24)
        write_list(self.b.upload_root(), [31], curr=31)
        self.assertEqual([(await (await c.get("/api/rooms", params={"did": d})).json())["map_id"] for d in (A, B)], [24, 31])
        for method, path in (("get", "/api/state"), ("get", "/api/rooms"), ("get", "/api/map.png"), ("post", "/api/command"),
                             ("post", "/api/rooms/action"), ("post", "/api/shortcuts/action")):
            res = await getattr(c, method)(path + "?did=77", **({"json": {"action": "start"}} if method == "post" else {}))
            self.assertEqual((res.status, (await res.json())["code"]), (404, "unknown_robot"), path)
        self.assertEqual((self.a.sent, self.b.sent), ([], []))


class UiTests(unittest.TestCase):
    def test_every_request_names_the_chosen_robot(self):
        out = run_module("""
import * as api from './lib/api.js';
const urls=[];globalThis.fetch=async u=>{urls.push(String(u).replace(/t=\\d+/,'T'));return {ok:true,text:async()=>'{"ok":true,"state":1}'}};
api.useRobot('1 2');
await api.getState();await api.getRooms('live');await api.command({});await api.roomAction({});await api.getShortcuts();
await api.shortcutAction({});await api.getBackups();await api.checkMap();
urls.push(api.mapImageUrl('1','live',false),api.backupImageUrl('100','f','m'));
globalThis.fetch=async()=>({ok:false,status:404,text:async()=>'{"ok":false,"code":"unknown_robot","error":"weg"}'});
const err=await api.getRooms('live').catch(e=>[e.message,e.code]);
const out={urls,err};
""")
        self.assertEqual([u for u in out["urls"] if not u.endswith("did=1%202")], [])
        self.assertEqual(out["urls"][0], "api/state?T&props=0&did=1%202")
        self.assertEqual(out["err"], ["weg", "unknown_robot"])

    def test_results_of_two_robots_with_the_same_id_stay_apart(self):
        out = run_module("""
import {groupEvents} from './lib/events.js';
const ev=[{kind:'command_result',did:'B',id:7},{kind:'command_result',did:'A',id:7},{kind:'command',did:'B',id:7},{kind:'command',did:'A',id:7}];
const out=groupEvents(ev).map(g=>[g.e.did,g.res.map(r=>r.did)]);
""")
        self.assertEqual(out, [["B", ["B"]], ["A", ["A"]]])


class TwoRobotProcessTests(test_process.AppProcess):
    """Die ganze Anwendung mit zwei Robotern ueber TLS, dazu ein Neustart mit denselben Daten."""

    async def robot(self, did, model):
        c = await Client.open(self.ports["BROKER_PORT"], f"device_{did}", [f"/ctrl/{did}/", f"/result/{did}/"])
        c.publish(f"/pair/{did}/u/{model}/", {"id": 1, "data": {"method": "dev_start", "params": {
            "ver": f"v{did}", "uid": "u", "model": model, "did": did}}})
        self.assertEqual((await c.message())[0], f"/result/{did}/")
        return c

    def status(self, c, did, model, siid, piid, value):
        c.publish(f"/status/{did}/u/{model}/eu/", {"data": {"method": "properties_changed", "params": [
            {"siid": siid, "piid": piid, "value": value}]}})

    async def scenario(self):
        web = f"http://127.0.0.1:{self.ports['WEB_PORT']}"
        a, b = await self.robot(A, MODEL_A), await self.robot(B, MODEL_B)
        tasshack = await Client.open(self.ports["BROKER_PORT"], "ha", [f"/status/{B}/u/{MODEL_B}/eu/"])
        data = Path(self.data_dir)
        write_list(data / "uploads" / "ali_dreame" / "u" / A, [24], curr=24)
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ssl._create_unverified_context())) as http:
            # Upload mit Hindernis landet beim richtigen Roboter
            blob = json.dumps({"mapstr": [{"id": 1, "map": frame(31, info={"ai_obstacle": [[1, 2, 3]]})}], "curr_id": 31})
            up = f"http://127.0.0.1:{self.ports['UPLOAD_HTTP_PORT']}/iot/tmp/000000/ali_dreame/u/{B}/9"
            self.assertEqual((await http.put(up, data=blob)).status, 200)
            self.assertTrue((data / "devices" / B / "obstacles.json").is_file())
            self.assertFalse((data / "obstacles.json").exists())
            # Kartenframe wird auf die Karte dieses Roboters umgeschrieben, die Spur bei ihm gesammelt
            self.status(b, B, MODEL_B, 6, 1, frame(5, info={"tr": "S7,7"}))
            _, msg = await tasshack.message()
            self.assertEqual(MapFrame.parse(msg["data"]["params"][0]["value"]).map_id, 31)
            self.status(a, A, MODEL_A, 3, 1, 11)
            self.status(b, B, MODEL_B, 3, 1, 22)
            await a.ping()
            await b.ping()

            async def state(did):
                return await (await http.get(f"{web}/api/state", params={"did": did})).json()

            sa, sb = await state(A), await state(B)
            self.assertEqual([(s["did"], s["model"], s["ver"], s["battery"], s["online"]) for s in (sa, sb)],
                             [(A, MODEL_A, "v1001", 11, True), (B, MODEL_B, "v1002", 22, True)])
            # Befehl an B: A bekommt nichts
            post = asyncio.create_task(http.post(f"{web}/api/command", params={"did": B}, json={"action": "locate"}))
            while True:
                topic, msg = await b.message(6)
                if msg.get("method") == "action":
                    break
            self.assertEqual((topic, msg["did"]), (f"/ctrl/{B}/", B))
            b.publish(f"/recv/{B}/u/{MODEL_B}/eu/", {"id": msg["id"], "data": {"result": {"code": 0}}})
            self.assertTrue((await (await post).json())["ok"])
            with self.assertRaises(TimeoutError):
                while True:
                    _, msg = await a.message(0.3)
                    self.assertNotEqual(msg.get("method"), "action")
            # Trennung von B laesst A online
            b.w.transport.abort()
            for _ in range(100):
                robots = {r["did"]: r["online"] for r in (await state(A))["robots"]}
                if not robots[B]:
                    break
                await asyncio.sleep(0.02)
            self.assertEqual(robots, {A: True, B: False})

    async def after_restart(self):
        async with aiohttp.ClientSession() as http:
            s = await (await http.get(f"http://127.0.0.1:{self.ports['WEB_PORT']}/api/state", params={"did": B})).json()
        self.assertEqual((s["did"], s["ver"], s["model"], [r["did"] for r in s["robots"]]), (B, "v1002", MODEL_B, [A, B]))

    def test_two_robots(self):
        proc = self.start()
        self.wait_ready(proc)

        async def run(step):
            try:
                await step()
            finally:
                while Client.instances:
                    Client.instances.pop().w.transport.abort()

        asyncio.run(run(self.scenario))
        proc.terminate()
        out, _ = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, out)
        self.assertNotIn("Traceback", out)
        # beim Beenden wird die gesammelte Spur geschrieben
        self.assertEqual((Path(self.data_dir) / "devices" / B / "map_path.txt").read_text(), "S7,7")
        self.assertFalse((Path(self.data_dir) / "map_path.txt").exists())
        proc = self.start(data_dir=self.data_dir)
        self.wait_ready(proc)
        asyncio.run(self.after_restart())


if __name__ == "__main__":
    unittest.main()
