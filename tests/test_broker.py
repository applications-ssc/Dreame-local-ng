"""Broker und Geraeteprotokoll gegen einen simulierten Roboter ueber TLS."""
import asyncio
import json
from pathlib import Path
import ssl
import struct
import sys
import tempfile
import time
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"
sys.path.insert(0, str(APP))
import broker as broker_mod
from broker import MqttBroker, _enc_str, _packet
from device import Device

CERT, KEY = str(APP / "certs" / "server_chain.pem"), str(APP / "certs" / "server.key")
MODEL = "dreame.vacuum.r2469a"


class Client:
    """MQTT-Client auf Paketebene."""

    instances: list = []

    @classmethod
    async def open(cls, port, cid=None, subs=(), keepalive=30):
        self = cls()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ctx.set_ciphers("ALL:@SECLEVEL=0")
        self.r, self.w = await asyncio.open_connection("127.0.0.1", port, ssl=ctx)
        cls.instances.append(self)
        if cid:
            self.w.write(_packet(1, 0, _enc_str("MQTT") + bytes([4, 2]) + struct.pack("!H", keepalive) + _enc_str(cid)))
            assert (await self.read())[0] == 2
        for flt in subs:
            self.w.write(_packet(8, 2, b"\0\1" + _enc_str(flt) + b"\0"))
            assert (await self.read())[0] == 9
        return self

    async def read(self, timeout=3.0):
        async with asyncio.timeout(timeout):
            return await MqttBroker._read(self.r)

    async def message(self, timeout=3.0):
        while True:
            typ, flags, body = await self.read(timeout)
            if typ == 3:
                n = int.from_bytes(body[:2], "big")
                return body[2:2 + n].decode(), json.loads(body[2 + n + (2 if flags & 6 else 0):])

    def publish(self, topic, obj):
        self.w.write(_packet(3, 0, _enc_str(topic) + json.dumps(obj).encode()))

    async def ping(self):
        self.w.write(_packet(12, 0, b""))
        while (await self.read())[0] != 13:
            pass

    async def closed(self, timeout=3.0):
        """Wartet, bis der Broker trennt."""
        try:
            async with asyncio.timeout(timeout):
                while await self.r.read(65536):
                    pass
        except ConnectionError:
            pass
        return True


class BrokerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dev = Device("1", "u", MODEL, "eu", publish=None, upload_base="http://x", data_dir=Path(tmp.name))

        async def online(cid, state):
            if cid.startswith("device_"):
                await self.dev.set_online(state)

        self.broker = MqttBroker(0, CERT, KEY, self.dev.on_message,
                                 on_connect=lambda c, u: online(c, True), on_disconnect=lambda c, u: online(c, False))
        self.dev._publish = self.broker.publish
        real, ready = asyncio.start_server, asyncio.get_running_loop().create_future()

        async def start_server(*a, **kw):
            srv = await real(*a, **kw)
            ready.set_result(srv.sockets[0].getsockname()[1])
            return srv

        with mock.patch.object(broker_mod.asyncio, "start_server", start_server):
            self.task = asyncio.create_task(self.broker.start())
            self.port = await ready
        self.addAsyncCleanup(self.close_clients)
        self.addAsyncCleanup(self.stop)

    async def close_clients(self):
        while Client.instances:
            Client.instances.pop().w.transport.abort()

    async def stop(self):
        if self.dev._poll_task:
            self.dev._poll_task.cancel()
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def robot(self, **kw):
        return await Client.open(self.port, "device_1", ["/ctrl/1/", "/result/1/"], **kw)

    async def until(self, cond, timeout=3.0):
        async with asyncio.timeout(timeout):
            while not cond():
                await asyncio.sleep(0.01)

    # F1
    async def test_stalled_subscriber_blocks_nobody_and_is_dropped(self):
        robot = await self.robot()
        ha = await Client.open(self.port, "ha", ["#"])
        ha.w.transport.pause_reading()
        with mock.patch.object(broker_mod, "WRITE_TIMEOUT", 0.5), self.assertLogs("broker", "WARNING"):
            big = {"data": {"method": "x", "params": {"a": "x" * 200_000}}}
            for _ in range(60):  # 12 MB, deutlich mehr als Kernelpuffer und MAX_QUEUE
                robot.publish("/status/1/u/m/eu/", big)
            t = time.monotonic()
            await robot.ping()
            self.assertLess(time.monotonic() - t, 2)
            await self.until(lambda: "ha" not in self.broker.sessions)
        self.assertIn("device_1", self.broker.sessions)
        with self.assertRaises(TimeoutError):
            await self.dev.send("get_properties", [], timeout=0.1)

    async def test_write_timeout_drops_client_below_queue_limit(self):
        ha = await Client.open(self.port, "ha", ["#"], keepalive=0)
        ha.w.transport.pause_reading()
        with mock.patch.object(broker_mod, "WRITE_TIMEOUT", 0.3), mock.patch.object(broker_mod, "MAX_QUEUE", 1 << 30), \
                self.assertLogs("broker", "WARNING") as logs:
            for _ in range(60):
                await self.broker.publish("t", b"x" * 200_000)
            await self.until(lambda: "ha" not in self.broker.sessions)
        self.assertIn("nimmt seit", logs.output[0])
        self.assertEqual(await self.broker.publish("t", b"x"), 0)

    async def test_order_is_kept(self):
        ha = await Client.open(self.port, "ha", ["#"])
        for i in range(300):
            await self.broker.publish("t", json.dumps(i))
        self.assertEqual([(await ha.message())[1] for _ in range(300)], list(range(300)))

    # F2
    async def test_dev_start_does_not_block_and_polls_everything(self):
        robot = await self.robot()
        robot.publish("/pair/1/u/m/", {"id": 5, "data": {"method": "dev_start", "params": {"did": "1", "uid": "u", "model": MODEL}}})
        robot.publish("/query/1/u/m/eu/", {"id": 9, "data": {"method": "local.query_time"}})
        self.assertEqual((await robot.message())[1], {"id": 5})
        seen, asked = [], 0
        while len(seen) < 5:
            _, msg = await robot.message()
            seen.append(msg["method"])
            if msg["method"] == "get_properties":
                asked += len(msg["params"])
                robot.publish("/recv/1/u/m/eu/", {"id": msg["id"], "data": {"result": []}})
        self.assertIn("local.time", seen[:2])
        self.assertGreater(asked, 12)  # mehr als der erste Block

    async def test_new_poll_replaces_running_one(self):
        robot = await self.robot()
        start = {"id": 5, "data": {"method": "dev_start", "params": {}}}
        robot.publish("/pair/1/u/m/", start)
        await self.until(lambda: self.dev._pending)
        first = self.dev._poll_task
        robot.publish("/pair/1/u/m/", start)
        await self.until(lambda: first.cancelled() and len(self.dev._pending) == 1)

    # F3
    async def test_unexpected_messages_keep_connection(self):
        robot = await self.robot()
        cases = [None, 1, "x", [1], {}, {"data": None}, {"data": [1]}, {"id": 1, "data": None}, {"id": [1], "data": {"result": 1}},
                 {"data": {"method": "dev_start", "params": [1]}}, {"data": {"method": "properties_changed", "params": [1, None]}},
                 {"data": {"method": "_otc.info", "params": {"params": 1}}},
                 {"data": {"method": "_sync.gen_tmp_presigned_url", "params": {"indexes": ["a"]}}}]
        with self.assertLogs("broker", "WARNING") as logs:
            for topic in ("/status/1/u/m/eu/", "/recv/1/u/m/eu/", "/query/1/u/m/eu/", "/pair/1/u/m/"):
                for case in cases:
                    robot.publish(topic, case)
            robot.w.write(_packet(3, 0, _enc_str("/status/1/u/m/eu/") + b"\xff\x00kein json"))
            await robot.ping()
        self.assertTrue(any("nicht verarbeitet" in x for x in logs.output))
        self.assertTrue(self.dev.online)

    # F4
    async def test_keepalive_timeout_marks_robot_offline(self):
        robot = await self.robot(keepalive=1)
        for _ in range(4):  # laenger als 1,5 s, aber mit Lebenszeichen
            await asyncio.sleep(0.5)
            await robot.ping()
        self.assertTrue(self.dev.online)
        t = time.monotonic()
        with self.assertLogs("broker", "WARNING"):
            await robot.closed()
        self.assertAlmostEqual(time.monotonic() - t, 1.5, delta=0.5)
        await self.until(lambda: not self.dev.online)

    async def test_keepalive_zero_means_no_limit(self):
        await self.robot(keepalive=0)
        with mock.patch.object(broker_mod, "CONNECT_TIMEOUT", 0.1):
            await asyncio.sleep(0.4)
        self.assertTrue(self.dev.online)

    # CONNECT / UNSUBSCRIBE
    async def test_nothing_is_processed_before_connect(self):
        self.dev.on_message = mock.AsyncMock()
        for packet in (_packet(3, 0, _enc_str("/status/1/u/m/eu/") + b"{}"), _packet(8, 2, b"\0\1" + _enc_str("#") + b"\0"), _packet(12, 0, b"")):
            c = await Client.open(self.port)
            c.w.write(packet)
            self.assertTrue(await c.closed())
        self.assertEqual(self.broker.sessions, {})
        self.assertEqual(self.dev.props, {})

    async def test_silent_client_without_connect_is_dropped(self):
        with mock.patch.object(broker_mod, "CONNECT_TIMEOUT", 0.2):
            c = await Client.open(self.port)
            self.assertTrue(await c.closed())

    async def test_second_connect_is_rejected(self):
        robot = await self.robot()
        robot.w.write(_packet(1, 0, _enc_str("MQTT") + bytes([4, 2, 0, 30]) + _enc_str("other")))
        self.assertTrue(await robot.closed())
        await self.until(lambda: not self.broker.sessions)

    async def test_unsubscribe_removes_only_named_filter(self):
        ha = await Client.open(self.port, "ha", ["a/#", "b"])
        ha.w.write(_packet(10, 2, b"\0\7" + _enc_str("a/#")))
        self.assertEqual(await ha.read(), (11, 0, b"\0\7"))
        self.assertEqual(await self.broker.publish("a/x", "1"), 0)
        self.assertEqual(await self.broker.publish("b", "2"), 1)
        self.assertEqual(await ha.message(), ("b", 2))

    async def test_reconnect_replaces_session_and_stays_online(self):
        old = await self.robot()
        new = await self.robot()
        self.assertTrue(await old.closed())
        await new.ping()
        self.assertTrue(self.dev.online)

    # F6
    async def test_stop_with_connected_clients_is_quick(self):
        robot = await self.robot()
        t = time.monotonic()
        await self.stop()
        self.assertLess(time.monotonic() - t, 2.5)
        self.assertTrue(await robot.closed())


if __name__ == "__main__":
    unittest.main()
