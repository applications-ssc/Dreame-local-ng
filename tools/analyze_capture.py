#!/usr/bin/env python3
"""Wertet einen tcpdump-Mitschnitt des Roboters aus (reines Python, keine Abhaengigkeiten).

Beantwortet: Laedt der Roboter nach REQUEST_MAP die Karte zu unserem lokalen
Upload-Port (z. B. <lan_ip>:19980) hoch, oder geht er direkt zur Dreame-Cloud?

    python3 tools/analyze_capture.py roboter.pcap --robot 192.168.10.50 \
        --local-ip 192.168.10.10 [--marker 2026-12-08T10:15:30Z] [--window 120]

Eingabe: klassisches pcap (tcpdump -w), Ethernet/Linux-cooked/Raw-IP, IPv4.
Der Inhalt von TLS-Verbindungen bleibt verschluesselt; fuer die Entscheidung
reichen Ziel, Port, SNI/DNS-Name und Bytemengen.
"""
from __future__ import annotations

import argparse
import datetime as dt
import socket
import struct
import sys
from collections import OrderedDict
from dataclasses import dataclass, field

LOCAL_UPLOAD_PORTS = {19980, 8443}
BROKER_PORTS = {19973, 19974}  # MQTT-Broker (Dreame 19973, MOVA im Compose oft 19974)
BIG_UPLOAD = 20_000  # Bytes vom Roboter, ab hier "Kartenupload-verdaechtig"


@dataclass
class Flow:
    proto: str
    dst: str
    dport: int
    first: float
    last: float
    pkts: int = 0
    up: int = 0      # Roboter -> Ziel (Nutzdaten)
    down: int = 0    # Ziel -> Roboter (Nutzdaten)
    sni: str = ""
    http: str = ""   # erste HTTP-Request-Zeile (unverschluesselt)
    samples: list = field(default_factory=list)


def _ip(b: bytes) -> str:
    return socket.inet_ntoa(b)


def iter_packets(path: str):
    """(zeit, ip_paket) aus einer pcap-Datei."""
    with open(path, "rb") as f:
        head = f.read(24)
        if len(head) < 24:
            raise SystemExit("keine gueltige pcap-Datei")
        magic = head[:4]
        if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            end = "<"
        elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            end = ">"
        else:
            raise SystemExit("kein klassisches pcap (tcpdump -w ... , nicht pcapng)")
        nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
        link = struct.unpack(end + "I", head[20:24])[0]
        while True:
            ph = f.read(16)
            if len(ph) < 16:
                return
            sec, frac, caplen, _ = struct.unpack(end + "IIII", ph)
            data = f.read(caplen)
            ts = sec + frac / (1e9 if nano else 1e6)
            ip = _strip_link(link, data)
            if ip:
                yield ts, ip


def _strip_link(link: int, d: bytes) -> bytes | None:
    if link == 1 and len(d) >= 14:               # Ethernet
        et, off = struct.unpack("!H", d[12:14])[0], 14
        while et in (0x8100, 0x88A8) and len(d) >= off + 4:   # VLAN
            et = struct.unpack("!H", d[off + 2:off + 4])[0]
            off += 4
        return d[off:] if et == 0x0800 else None
    if link == 113 and len(d) >= 16:             # Linux cooked v1
        return d[16:] if struct.unpack("!H", d[14:16])[0] == 0x0800 else None
    if link == 276 and len(d) >= 20:             # Linux cooked v2
        return d[20:] if struct.unpack("!H", d[0:2])[0] == 0x0800 else None
    if link in (101, 12):                        # Raw IP
        return d if d and d[0] >> 4 == 4 else None
    return None


def parse_ip(ip: bytes):
    if len(ip) < 20 or ip[0] >> 4 != 4:
        return None
    ihl = (ip[0] & 15) * 4
    proto = ip[9]
    total = struct.unpack("!H", ip[2:4])[0]
    payload = ip[ihl:total if 0 < total <= len(ip) else len(ip)]
    return _ip(ip[12:16]), _ip(ip[16:20]), proto, payload


def tls_sni(data: bytes) -> str:
    """SNI aus einem TLS-ClientHello (leer, wenn keins)."""
    try:
        if data[0] != 22 or data[5] != 1:
            return ""
        p = 5 + 4 + 2 + 32
        p += 1 + data[p]
        p += 2 + struct.unpack("!H", data[p:p + 2])[0]
        p += 1 + data[p]
        end = p + 2 + struct.unpack("!H", data[p:p + 2])[0]
        p += 2
        while p + 4 <= end:
            typ, ln = struct.unpack("!HH", data[p:p + 4])
            if typ == 0:
                nl = struct.unpack("!H", data[p + 7:p + 9])[0]
                return data[p + 9:p + 9 + nl].decode("ascii", "replace")
            p += 4 + ln
    except (IndexError, struct.error):
        pass
    return ""


def dns_names(data: bytes) -> dict[str, str]:
    """A-Antworten einer DNS-Nachricht: ip -> name."""
    out: dict[str, str] = {}
    try:
        if len(data) < 12 or not data[2] & 0x80:
            return out
        qd, an = struct.unpack("!HH", data[4:8])

        def name(p):
            labels, jumped, end = [], False, p
            while True:
                n = data[p]
                if n == 0:
                    p += 1
                    break
                if n & 0xC0 == 0xC0:
                    if not jumped:
                        end = p + 2
                    p, jumped = ((n & 0x3F) << 8) | data[p + 1], True
                    continue
                labels.append(data[p + 1:p + 1 + n].decode("ascii", "replace"))
                p += 1 + n
            return ".".join(labels), (end if jumped else p)

        p = 12
        for _ in range(qd):
            _, p = name(p)
            p += 4
        for _ in range(an):
            nm, p = name(p)
            typ, _, _, rl = struct.unpack("!HHIH", data[p:p + 10])
            p += 10
            if typ == 1 and rl == 4:
                out[_ip(data[p:p + 4])] = nm
            p += rl
    except (IndexError, struct.error):
        pass
    return out


def analyze(path: str, robot: str):
    flows: "OrderedDict[tuple, Flow]" = OrderedDict()
    dns: dict[str, str] = {}
    for ts, ip in iter_packets(path):
        parsed = parse_ip(ip)
        if not parsed:
            continue
        src, dst, proto, pl = parsed
        if proto == 17 and len(pl) >= 8:
            sport, dport = struct.unpack("!HH", pl[:4])
            if dst == robot and sport == 53:
                dns.update(dns_names(pl[8:]))
        if proto not in (6, 17) or robot not in (src, dst) or len(pl) < 8:
            continue
        sport, dport = struct.unpack("!HH", pl[:4])
        if proto == 6:
            if len(pl) < 20:
                continue
            body = pl[(pl[12] >> 4) * 4:]
            pname = "tcp"
        else:
            body, pname = pl[8:], "udp"
        if src == robot:
            peer, port, upstream = dst, dport, True
        else:
            peer, port, upstream = src, sport, False
        if port == 53 and pname == "udp":
            continue
        key = (pname, peer, port)
        fl = flows.get(key)
        if fl is None:
            fl = flows[key] = Flow(pname, peer, port, ts, ts)
        fl.last, fl.pkts = ts, fl.pkts + 1
        if upstream:
            fl.up += len(body)
            if not fl.sni and body:
                fl.sni = tls_sni(body)
            if not fl.http and body[:4] in (b"PUT ", b"POST", b"GET ", b"HEAD"):
                fl.http = body.split(b"\r\n", 1)[0][:120].decode("ascii", "replace")
        else:
            fl.down += len(body)
    return flows, dns


def classify(fl: Flow, local_ip: str, broker_ports=BROKER_PORTS) -> str:
    if fl.dst == local_ip and fl.dport in LOCAL_UPLOAD_PORTS:
        return "LOKALER-UPLOAD"
    if fl.dst == local_ip and fl.dport in broker_ports:
        return "LOKALER-BROKER"
    if local_ip and fl.dst == local_ip:
        return "LOKAL-SONSTIGES"  # eigener Host, nie "Cloud"
    if fl.up >= BIG_UPLOAD:
        return "CLOUD-UPLOAD?"
    return "sonstiges"


def verdict(flows, local_ip: str, t0: float | None, window: float, broker_ports=BROKER_PORTS) -> list[str]:
    def in_window(fl: Flow) -> bool:
        return t0 is None or t0 - 5 <= fl.first <= t0 + window

    local = [f for f in flows.values() if classify(f, local_ip, broker_ports) == "LOKALER-UPLOAD" and f.up and in_window(f)]
    cloud = [f for f in flows.values() if classify(f, local_ip, broker_ports) == "CLOUD-UPLOAD?" and in_window(f)]
    lines = []
    if local:
        total = sum(f.up for f in local)
        lines.append(f"-> Der Roboter laedt LOKAL hoch ({total} Bytes zu {local_ip}, Ports "
                     f"{sorted({f.dport for f in local})}). Der Upload-Port wird genutzt.")
    if cloud:
        names = sorted({f.sni or f.dst for f in cloud})
        lines.append("-> Grosse Uploads direkt zur Cloud: " + ", ".join(names)
                     + ". Der lokale Upload-Server wird dafuer nicht benutzt.")
    if not local and not cloud:
        lines.append("-> Kein grosser Upload im Zeitfenster. Marker/Fenster pruefen, oder der "
                     "Roboter hat auf REQUEST_MAP nicht hochgeladen (z. B. Docked ohne Aenderung).")
    if local and cloud:
        lines.append("   (beides zugleich: lokal UND Cloud, Zuordnung ueber die Zeiten pruefen)")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pcap")
    ap.add_argument("--robot", required=True, help="IP des Roboters")
    ap.add_argument("--local-ip", default="", help="IP des Cloud-Ersatz-Hosts im ROBO-LAN (lan_ip)")
    ap.add_argument("--marker", help="Zeitpunkt des REQUEST_MAP (ISO, UTC, z. B. 2026-12-08T10:15:30Z)")
    ap.add_argument("--broker-port", type=int, action="append", default=[],
                    help="zusaetzlicher lokaler MQTT-Broker-Port (Standard: 19973, 19974); mehrfach moeglich")
    ap.add_argument("--window", type=float, default=120, help="Sekunden nach dem Marker (Standard 120)")
    a = ap.parse_args(argv)

    broker_ports = BROKER_PORTS | set(a.broker_port)
    flows, dns = analyze(a.pcap, a.robot)
    if not flows:
        print("Keine Pakete des Roboters gefunden – --robot/Schnittstelle pruefen.")
        return 1
    t_first = min(f.first for f in flows.values())
    t0 = None
    if a.marker:
        t0 = dt.datetime.fromisoformat(a.marker.replace("Z", "+00:00")).timestamp()
    ref = t0 if t0 is not None else t_first
    print(f"Bezugszeit: {'Marker' if t0 is not None else 'erstes Paket'} "
          f"{dt.datetime.fromtimestamp(ref, dt.timezone.utc):%Y-%m-%d %H:%M:%S}Z\n")
    print(f"{'ab[s]':>7} {'dauer':>6} {'Ziel':<24} {'Name':<34} {'hoch':>9} {'runter':>9}  Einstufung")
    for fl in sorted(flows.values(), key=lambda f: f.first):
        name = fl.sni or dns.get(fl.dst, "")
        print(f"{fl.first - ref:7.1f} {fl.last - fl.first:6.1f} {fl.dst + ':' + str(fl.dport):<24} "
              f"{name[:34]:<34} {fl.up:9d} {fl.down:9d}  {classify(fl, a.local_ip, broker_ports)}"
              + (f"  [{fl.http}]" if fl.http else ""))
    print()
    for line in verdict(flows, a.local_ip, t0, a.window, broker_ports):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
