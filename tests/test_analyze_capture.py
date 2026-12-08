"""tools/analyze_capture.py mit synthetischem pcap (keine echten Daten)."""
import socket
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import analyze_capture as ac

ROBOT, LOCAL, CLOUD = "10.0.0.50", "10.0.0.10", "203.0.113.7"
T0 = 1_800_000_000.0


def eth_ip(src, dst, proto, payload):
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), 0, 0, 64, proto, 0,
                     socket.inet_aton(src), socket.inet_aton(dst)) + payload
    return b"\x00" * 12 + b"\x08\x00" + ip


def tcp(src, dst, sport, dport, data=b""):
    return eth_ip(src, dst, 6, struct.pack("!HHIIBBHHH", sport, dport, 0, 0, 0x50, 0x18, 0, 0, 0) + data)


def udp(src, dst, sport, dport, data):
    return eth_ip(src, dst, 17, struct.pack("!HHHH", sport, dport, 8 + len(data), 0) + data)


def client_hello(sni):
    name = sni.encode()
    ext = struct.pack("!HHHBH", 0, len(name) + 5, len(name) + 3, 0, len(name)) + name
    body = b"\x03\x03" + b"\x00" * 32 + b"\x00" + b"\x00\x02\x13\x01" + b"\x01\x00" + struct.pack("!H", len(ext)) + ext
    hs = b"\x01" + struct.pack("!I", len(body))[1:] + body
    return b"\x16\x03\x01" + struct.pack("!H", len(hs)) + hs


def dns_answer(name, ip):
    q = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00"
    return (struct.pack("!HHHHHH", 1, 0x8180, 1, 1, 0, 0) + q + b"\x00\x01\x00\x01"
            + b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + socket.inet_aton(ip))


def write_pcap(path, packets):
    with open(path, "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for ts, data in packets:
            f.write(struct.pack("<IIII", int(ts), int((ts % 1) * 1e6), len(data), len(data)) + data)


class AnalyzeCaptureTests(unittest.TestCase):
    def run_capture(self, packets, **kw):
        with tempfile.NamedTemporaryFile(suffix=".pcap") as tmp:
            write_pcap(tmp.name, packets)
            flows, dns = ac.analyze(tmp.name, ROBOT)
        return flows, dns, ac.verdict(flows, LOCAL, kw.get("t0"), 120)

    def test_local_upload_detected(self):
        pk = [(T0 + 1, tcp(ROBOT, LOCAL, 40000, 19980, b"PUT /iot/tmp/000000/ali_dreame/x/9 HTTP/1.1\r\n")),
              (T0 + 2, tcp(ROBOT, LOCAL, 40000, 19980, b"x" * 30000)),
              (T0 + 3, tcp(LOCAL, ROBOT, 19980, 40000, b"HTTP/1.1 200 OK\r\n\r\nok"))]
        flows, _, v = self.run_capture(pk, t0=T0)
        fl = flows[("tcp", LOCAL, 19980)]
        self.assertEqual(ac.classify(fl, LOCAL), "LOKALER-UPLOAD")
        self.assertTrue(fl.http.startswith("PUT "))
        self.assertIn("LOKAL", v[0])

    def test_direct_cloud_upload_with_sni_and_dns(self):
        pk = [(T0, udp("10.0.0.1", ROBOT, 53, 5353, dns_answer("oss.cloud.example", CLOUD))),
              (T0 + 1, tcp(ROBOT, CLOUD, 40001, 443, client_hello("oss.cloud.example"))),
              (T0 + 2, tcp(ROBOT, CLOUD, 40001, 443, b"\x17" * 50000))]
        flows, dns, v = self.run_capture(pk, t0=T0)
        fl = flows[("tcp", CLOUD, 443)]
        self.assertEqual(fl.sni, "oss.cloud.example")
        self.assertEqual(dns[CLOUD], "oss.cloud.example")
        self.assertEqual(ac.classify(fl, LOCAL), "CLOUD-UPLOAD?")
        self.assertTrue(any("Cloud" in line and "oss.cloud.example" in line for line in v))

    def test_no_big_upload_reports_nothing_found(self):
        pk = [(T0 + 1, tcp(ROBOT, LOCAL, 40002, 19973, b"\x30" * 100))]
        flows, _, v = self.run_capture(pk, t0=T0)
        self.assertEqual(ac.classify(flows[("tcp", LOCAL, 19973)], LOCAL), "LOKALER-BROKER")
        self.assertIn("Kein grosser Upload", v[0])

    def test_mova_broker_port_is_not_cloud(self):
        """Regression: MOVA-Broker (19974) zusammen mit lokalem Upload ergab 'Cloud'."""
        pk = [(T0 + 1, tcp(ROBOT, LOCAL, 40010, 19974, b"\x30" * 40000)),
              (T0 + 1.5, tcp(ROBOT, LOCAL, 40010, 19974, b"\x30" * 40000)),
              (T0 + 2, tcp(ROBOT, LOCAL, 40011, 19980, b"PUT /iot/tmp/000000/ali_dreame/u/d/1 HTTP/1.1\r\n")),
              (T0 + 3, tcp(ROBOT, LOCAL, 40011, 19980, b"x" * 30000))]
        flows, _, v = self.run_capture(pk, t0=T0)
        self.assertEqual(ac.classify(flows[("tcp", LOCAL, 19974)], LOCAL), "LOKALER-BROKER")
        self.assertTrue(any("LOKAL" in line for line in v))
        self.assertFalse(any("Cloud" in line for line in v))

    def test_unknown_port_on_own_host_is_not_cloud(self):
        pk = [(T0 + 1, tcp(ROBOT, LOCAL, 40012, 12345, b"\x30" * 50000))]
        flows, _, v = self.run_capture(pk, t0=T0)
        self.assertEqual(ac.classify(flows[("tcp", LOCAL, 12345)], LOCAL), "LOKAL-SONSTIGES")
        self.assertIn("Kein grosser Upload", v[0])

    def test_extra_broker_port_option(self):
        pk = [(T0 + 1, tcp(ROBOT, LOCAL, 40013, 19999, b"\x30" * 100))]
        flows, _, _ = self.run_capture(pk, t0=T0)
        fl = flows[("tcp", LOCAL, 19999)]
        self.assertEqual(ac.classify(fl, LOCAL, {19999}), "LOKALER-BROKER")

    def test_traffic_before_marker_window_is_ignored(self):
        pk = [(T0 - 600, tcp(ROBOT, CLOUD, 40003, 443, b"\x17" * 50000))]
        _, _, v = self.run_capture(pk, t0=T0)
        self.assertIn("Kein grosser Upload", v[0])

    def test_pcapng_is_rejected(self):
        with tempfile.NamedTemporaryFile(suffix=".pcap") as tmp:
            tmp.write(b"\x0a\x0d\x0d\x0a" + b"\x00" * 40)
            tmp.flush()
            with self.assertRaises(SystemExit):
                list(ac.iter_packets(tmp.name))


if __name__ == "__main__":
    unittest.main()
