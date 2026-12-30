"""Start und Ende des ganzen Prozesses: Exitcodes, SIGTERM, atomares Schreiben."""
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"
sys.path.insert(0, str(APP))
import fsutil


def free_ports(n):
    socks = [socket.socket() for _ in range(n)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


class AppProcess(unittest.TestCase):
    """Startet die ganze Anwendung mit freien Ports und eigenem Datenverzeichnis."""

    def start(self, busy=None, data_dir=None):
        if data_dir is None:
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            data_dir = tmp.name
        self.data_dir = data_dir
        names = ("BROKER_PORT", "WEB_PORT", "UPLOAD_PORT", "UPLOAD_HTTP_PORT", "API_PORT")
        self.ports = dict(zip(names, free_ports(len(names)), strict=True))
        env = {k: v for k, v in os.environ.items() if k not in ("MQTT_HOST", "LAN_IP")}
        env.update({k: str(v) for k, v in self.ports.items()}, DATA_DIR=data_dir, OPTIONS_FILE=str(Path(data_dir) / "none.json"))
        if busy:
            blocker = socket.socket()
            self.addCleanup(blocker.close)
            blocker.bind(("0.0.0.0", self.ports[busy]))
            blocker.listen()
        proc = subprocess.Popen([sys.executable, str(APP / "main.py")], env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(lambda: (proc.poll() is None and proc.kill(), proc.wait(), proc.stdout.close()))
        return proc

    def wait_ready(self, proc):
        deadline = time.monotonic() + 20
        while True:
            try:
                socket.create_connection(("127.0.0.1", self.ports["WEB_PORT"]), 1).close()
                return
            except OSError:
                self.assertIsNone(proc.poll())
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)


class ProcessTests(AppProcess):
    def test_busy_port_is_reported_and_exits_with_1(self):
        procs = {name: self.start(busy=port) for name, port in (("broker", "BROKER_PORT"), ("web", "WEB_PORT"))}
        for name, proc in procs.items():
            with self.subTest(name):
                out, _ = proc.communicate(timeout=20)
                self.assertEqual(proc.returncode, 1, out)
                self.assertIn(f"Dienst '{name}' ausgefallen", out)

    def test_sigterm_exits_with_0(self):
        proc = self.start()
        self.wait_ready(proc)
        conn = socket.create_connection(("127.0.0.1", self.ports["BROKER_PORT"]))  # haengender Client
        self.addCleanup(conn.close)
        t = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, out)
        self.assertLess(time.monotonic() - t, 8)  # docker stop bricht nach 10 s hart ab
        self.assertIn("Beendet", out)
        self.assertNotIn("Traceback", out)


class AtomicWriteTests(unittest.TestCase):
    def test_failed_write_keeps_old_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            fsutil.write_atomic(path, "alt")
            with mock.patch.object(fsutil.os, "replace", side_effect=OSError), self.assertRaises(OSError):
                fsutil.write_atomic(path, "neu")
            self.assertEqual(path.read_text(), "alt")
            fsutil.write_atomic(path, "neu")
            self.assertEqual(path.read_text(), "neu")


if __name__ == "__main__":
    unittest.main()
