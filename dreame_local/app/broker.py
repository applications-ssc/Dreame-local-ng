"""Minimaler MQTT-Broker (TLS) als Cloud-Ersatz fuer Dreame-Roboter.

Unterstuetzt CONNECT, SUBSCRIBE, PUBLISH (QoS 0/1/2), PING, DISCONNECT
und routet Nachrichten anhand der Topic-Filter. Authentifizierung wird
bewusst nicht geprueft (nur Roboter und die Tasshack-Integration verbinden sich).

Jeder Client hat eine eigene Sendewarteschlange. Ein Client, der nicht mehr
liest, wird getrennt und haelt weder den Roboter noch andere Clients auf.
"""
from __future__ import annotations

import asyncio
import logging
import re
import ssl
import struct
from collections import deque
from dataclasses import dataclass, field
from typing import Awaitable, Callable

import events

log = logging.getLogger("broker")

PublishCb = Callable[[str, bytes], Awaitable[None]]
EventCb = Callable[[str, str | None], Awaitable[None]]

CONNECT_TIMEOUT = 30.0  # s bis zum CONNECT nach dem Verbindungsaufbau
WRITE_TIMEOUT = 10.0  # s, die ein Client die Annahme von Daten hoechstens blockieren darf
MAX_QUEUE = 4 * 1024 * 1024  # Bytes je Client (Live-Karten haben etwa 12-33 KB)


class ProtocolError(Exception):
    """Client haelt sich nicht an MQTT; die Verbindung wird beendet."""


def _enc_str(s: str) -> bytes:
    b = s.encode()
    return struct.pack("!H", len(b)) + b


def _enc_len(n: int) -> bytes:
    out = b""
    while True:
        d = n % 128
        n //= 128
        out += bytes([d | (0x80 if n else 0)])
        if not n:
            return out


def _packet(typ: int, flags: int, body: bytes) -> bytes:
    return bytes([(typ << 4) | flags]) + _enc_len(len(body)) + body


def topic_matches(flt: str, topic: str) -> bool:
    ft, tt = flt.split("/"), topic.split("/")
    for i, part in enumerate(ft):
        if part == "#":
            return True
        if i >= len(tt):
            return False
        if part != "+" and part != tt[i]:
            return False
    return len(ft) == len(tt)


@dataclass(eq=False)  # Vergleich nach Identitaet: Sessions liegen in einem set
class Session:
    client_id: str = ""
    username: str = ""
    filters: list[str] = field(default_factory=list)
    writer: asyncio.StreamWriter | None = None
    peer: str = ""
    keepalive: int = 0
    connected: bool = False
    task: asyncio.Task | None = None
    _pid: int = 0
    _queue: deque[bytes] = field(default_factory=deque)
    _queued: int = 0
    _wake: asyncio.Event = field(default_factory=asyncio.Event)
    _dropped: bool = False

    def next_pid(self) -> int:
        self._pid = (self._pid % 65534) + 1
        return self._pid

    def send(self, packet: bytes) -> bool:
        """Paket einreihen, ohne zu warten. False, wenn der Client nicht (mehr) erreichbar ist."""
        if self._dropped or self.writer is None or self.writer.is_closing():
            return False
        if self._queued + len(packet) > MAX_QUEUE:
            self.drop(f"Sendewarteschlange über {MAX_QUEUE // 1024} KB")
            return False
        self._queue.append(packet)
        self._queued += len(packet)
        self._wake.set()
        return True

    async def run_sender(self) -> None:
        assert self.writer
        try:
            while True:
                await self._wake.wait()
                self._wake.clear()
                while self._queue:
                    packet = self._queue.popleft()
                    self._queued -= len(packet)
                    self.writer.write(packet)
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await self.writer.drain()
        except TimeoutError:
            self.drop(f"nimmt seit {WRITE_TIMEOUT:.0f} s keine Daten an")
        except OSError as exc:  # Verbindung weg (auch ConnectionError, SSLError)
            log.debug("Senden an %s beendet: %s", self.client_id, exc)
            self.abort()

    def abort(self) -> None:
        """Sofort trennen; die Leseschleife endet dadurch ebenfalls."""
        self._dropped = True
        self._queue.clear()
        self._queued = 0
        if self.writer is not None:
            self.writer.transport.abort()

    def drop(self, reason: str) -> None:
        if self._dropped:
            return
        log.warning("Trenne %s (%s): %s", self.client_id or "Client", self.peer, reason)
        events.add("mqtt_drop", client_id=self.client_id, peer=self.peer, reason=reason)
        self.abort()


class MqttBroker:
    def __init__(
        self,
        port: int,
        cert: str,
        key: str,
        on_publish: PublishCb,
        on_connect: EventCb | None = None,
        on_disconnect: EventCb | None = None,
        device_ip: str = "",
        transform: Callable[[str, bytes], Awaitable[bytes]] | None = None,
    ) -> None:
        self.port = port
        self.on_publish = on_publish
        self.on_connect = on_connect
        self.on_disconnect = on_disconnect
        self.device_ips = set(re.split(r"[,;\s]+", device_ip.strip())) - {""}
        self.transform = transform
        self.sessions: dict[str, Session] = {}
        self._open: set[Session] = set()  # alle Verbindungen, auch vor CONNECT
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(cert, key)
        try:
            self.ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            self.ctx.set_ciphers("ALL:@SECLEVEL=0")
        except Exception:  # pragma: no cover
            pass
        # Der Roboter schickt kein Client-Zertifikat, wir fragen auch keins ab.
        self.ctx.verify_mode = ssl.CERT_NONE

    async def start(self) -> None:
        server = await asyncio.start_server(self._handle, "0.0.0.0", self.port, ssl=self.ctx)
        log.info("MQTT-Broker lauscht auf :%d (TLS)", self.port)
        try:
            # Nicht serve_forever(): das wartet beim Beenden ab Python 3.12, bis
            # alle Clients von selbst gehen.
            await asyncio.Event().wait()
        finally:
            server.close()
            await self._close_clients()

    async def _close_clients(self, timeout: float = 1.0) -> None:
        tasks = [s.task for s in self._open if s.task is not None]
        for sess in list(self._open):
            if sess.writer is not None:
                sess.writer.close()
        if tasks:
            _, late = await asyncio.wait(tasks, timeout=timeout)
            if late:
                for sess in list(self._open):
                    sess.abort()
                await asyncio.wait(late, timeout=timeout)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer_info = writer.get_extra_info("peername")
        peer = str(peer_info)
        peer_host = str(peer_info[0]) if isinstance(peer_info, tuple) and peer_info else ""
        sess = Session(writer=writer, peer=peer, task=asyncio.current_task())
        self._open.add(sess)
        sender = asyncio.create_task(sess.run_sender(), name=f"mqtt-send {peer}")
        log.info("Client verbunden: %s", peer)
        try:
            while True:
                # MQTT 3.1.1, 3.1.2.10: nach 1,5 x Keepalive ohne Paket gilt der
                # Client als weg (0 = Keepalive aus).
                limit = (sess.keepalive * 1.5 or None) if sess.connected else CONNECT_TIMEOUT
                try:
                    async with asyncio.timeout(limit):
                        typ, flags, body = await self._read(reader)
                except TimeoutError:
                    sess.drop(f"kein Lebenszeichen (Keepalive {sess.keepalive} s)" if sess.connected else "kein CONNECT")
                    break
                if sess.connected == (typ == 1):
                    raise ProtocolError("zweites CONNECT" if typ == 1 else f"Pakettyp {typ} vor CONNECT")
                if typ == 1:
                    self._connect(sess, body)
                    # Nur der echte Roboter darf sich als device_<did> melden.
                    # Ein Testclient mit denselben Zugangsdaten wuerde sonst
                    # die Session besetzen und echte Uploads verhindern.
                    if (
                        sess.client_id.startswith("device_")
                        and self.device_ips
                        and peer_host not in self.device_ips
                    ):
                        log.warning(
                            "CONNECT %s von %s abgelehnt (erwartet %s)",
                            sess.client_id,
                            peer_host,
                            ", ".join(sorted(self.device_ips)),
                        )
                        events.add(
                            "mqtt_reject",
                            client_id=sess.client_id,
                            peer=peer,
                            expected=", ".join(sorted(self.device_ips)),
                        )
                        writer.write(_packet(2, 0, b"\x00\x05"))
                        await writer.drain()
                        break
                    old = self.sessions.get(sess.client_id)
                    if old is not None and old is not sess:
                        log.warning(
                            "CONNECT %s von %s: ersetze bestehende Session von %s",
                            sess.client_id,
                            peer,
                            old.peer,
                        )
                        events.add(
                            "mqtt_takeover",
                            client_id=sess.client_id,
                            peer=peer,
                            replaced=old.peer,
                        )
                        if old.writer is not None:
                            old.writer.close()
                    self.sessions[sess.client_id] = sess
                    sess.connected = True
                    sess.send(_packet(2, 0, b"\x00\x00"))
                    log.info("CONNECT %s user=%s von %s", sess.client_id, sess.username, peer)
                    events.add("mqtt_connect", client_id=sess.client_id, peer=peer)
                    if self.on_connect:
                        await self.on_connect(sess.client_id, sess.username or None)
                elif typ == 8:
                    pid = body[0:2]
                    p, granted = 2, []
                    while p < len(body):
                        ln = int.from_bytes(body[p : p + 2], "big")
                        flt = body[p + 2 : p + 2 + ln].decode(errors="replace")
                        p += 2 + ln + 1
                        if flt not in sess.filters:
                            sess.filters.append(flt)
                        granted.append(1)
                        log.info("SUBSCRIBE %s von %s", flt, sess.client_id)
                        events.add("subscribe", client_id=sess.client_id, topic=flt)
                    sess.send(_packet(9, 0, pid + bytes(granted)))
                elif typ == 3:
                    ln = int.from_bytes(body[0:2], "big")
                    topic = body[2 : 2 + ln].decode(errors="replace")
                    qos = (flags >> 1) & 3
                    off = 2 + ln
                    pid = body[off : off + 2] if qos else b""
                    payload = body[off + (2 if qos else 0) :]
                    if qos == 1:
                        sess.send(_packet(4, 0, pid))
                    elif qos == 2:
                        sess.send(_packet(5, 0, pid))
                    try:
                        await self.on_publish(topic, payload)
                    except Exception as exc:
                        # Eine unerwartete Nachricht darf den Roboter nicht trennen.
                        log.warning("Nachricht auf %s nicht verarbeitet: %s: %s", topic, type(exc).__name__, exc)
                        log.debug("Details", exc_info=True)
                        events.add("message_error", topic=topic, error=f"{type(exc).__name__}: {exc}", size=len(payload))
                    # Nachricht an die uebrigen Abonnenten weiterleiten.
                    # Ohne das erreichen Status-/Karten-Updates des Roboters
                    # nie die Tasshack-Integration (die lauscht auf /status/).
                    forwarded = payload
                    if self.transform is not None:
                        try:
                            forwarded = await self.transform(topic, payload)
                        except Exception:
                            forwarded = payload
                    await self.publish(topic, forwarded, qos=1, exclude=sess)
                elif typ == 6:  # PUBREL
                    sess.send(_packet(7, 0, body[:2]))
                elif typ == 12:  # PINGREQ
                    sess.send(_packet(13, 0, b""))
                elif typ == 10:  # UNSUBSCRIBE
                    p = 2
                    while p < len(body):
                        ln = int.from_bytes(body[p : p + 2], "big")
                        flt = body[p + 2 : p + 2 + ln].decode(errors="replace")
                        p += 2 + ln
                        if flt in sess.filters:
                            sess.filters.remove(flt)
                        log.info("UNSUBSCRIBE %s von %s", flt, sess.client_id)
                        events.add("unsubscribe", client_id=sess.client_id, topic=flt)
                    sess.send(_packet(11, 0, body[0:2]))
                elif typ == 14:  # DISCONNECT
                    break
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        except ProtocolError as exc:
            log.warning("Trenne %s (%s): %s", sess.client_id or "Client", peer, exc)
        except Exception:  # pragma: no cover
            log.exception("Broker-Fehler bei %s", peer)
        finally:
            sender.cancel()
            self._open.discard(sess)
            # Nur die *aktuelle* Session darf den Online-Status loeschen.
            # Bei einem schnellen Reconnect ist die alte Session noch nicht
            # beendet; ihr Disconnect darf die neue nicht als offline markieren.
            current = bool(sess.client_id) and self.sessions.get(sess.client_id) is sess
            if current:
                self.sessions.pop(sess.client_id, None)
            writer.close()
            log.info("Client getrennt: %s (%s)%s", sess.client_id, peer, "" if current else " [alte Session]")
            events.add("mqtt_disconnect", client_id=sess.client_id, peer=peer)
            if current and self.on_disconnect:
                await self.on_disconnect(sess.client_id, sess.username or None)

    @staticmethod
    async def _read(reader: asyncio.StreamReader) -> tuple[int, int, bytes]:
        h = await reader.readexactly(1)
        typ, flags = h[0] >> 4, h[0] & 0x0F
        mult, rl = 1, 0
        while True:
            d = await reader.readexactly(1)
            rl += (d[0] & 0x7F) * mult
            mult *= 128
            if not d[0] & 0x80:
                break
            if mult > 128**3:
                raise ProtocolError("ungültige Paketlänge")
        body = await reader.readexactly(rl) if rl else b""
        return typ, flags, body

    @staticmethod
    def _connect(sess: Session, body: bytes) -> None:
        ln = int.from_bytes(body[0:2], "big")
        p = 2 + ln
        flags = body[p + 1]
        sess.keepalive = int.from_bytes(body[p + 2 : p + 4], "big")
        p += 4
        ln = int.from_bytes(body[p : p + 2], "big")
        sess.client_id = body[p + 2 : p + 2 + ln].decode(errors="replace")
        p += 2 + ln
        if flags & 0x04:
            for _ in range(2):
                ln = int.from_bytes(body[p : p + 2], "big")
                p += 2 + ln
        if flags & 0x80:
            ln = int.from_bytes(body[p : p + 2], "big")
            sess.username = body[p + 2 : p + 2 + ln].decode(errors="replace")
            p += 2 + ln
        if flags & 0x40:
            ln = int.from_bytes(body[p : p + 2], "big")
            p += 2 + ln

    def clients(self) -> list[dict]:
        return [
            {"client_id": s.client_id, "peer": s.peer, "topics": s.filters}
            for s in self.sessions.values()
        ]

    async def publish(
        self, topic: str, payload: bytes | str, qos: int = 1, exclude: Session | None = None
    ) -> int:
        """An alle passenden Abonnenten einreihen (wartet nicht); liefert deren Anzahl."""
        if isinstance(payload, str):
            payload = payload.encode()
        sent = 0
        for sess in list(self.sessions.values()):
            if sess is exclude:
                continue
            if not any(topic_matches(f, topic) for f in sess.filters):
                continue
            pid = struct.pack("!H", sess.next_pid()) if qos else b""
            sent += sess.send(_packet(3, (qos << 1) & 0x06, _enc_str(topic) + pid + payload))
        return sent
