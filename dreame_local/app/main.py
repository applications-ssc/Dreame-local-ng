"""Dreame Local NG – Einstiegspunkt.

Startet den MQTT-Broker (Cloud-Ersatz), die Geraeteprotokoll-Schicht,
die Home-Assistant-MQTT-Bruecke und die Web-UI.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import ssl
import sys
from pathlib import Path

import aiohttp
from aiohttp import web

from api import DreameApi
import events
from broker import MqttBroker
import obstacles
from device import DEFAULT_ARCHIVE_KEEP, Device, archive_target, archive_upload, load_identity
from fleet import STATE_DIR, Fleet, saved_dids, valid_did
from frames import FrameRelay
from ha import HaBridge
import uploads
from web import Web

HERE = Path(__file__).resolve().parent
OPTIONS = Path(os.environ.get("OPTIONS_FILE", "/data/options.json"))
VERSION = "0.13.2"
DEFAULT_MODEL = "dreame.vacuum.r2469a"


def load_options() -> dict:
    opts: dict = {}
    if OPTIONS.exists():
        opts.update(json.loads(OPTIONS.read_text()))
    # Umgebungsvariablen fuer den Testbetrieb ausserhalb von HA
    for key in (
        "device_did",
        "device_uid",
        "device_model",
        "region",
        "mqtt_host",
        "mqtt_port",
        "mqtt_username",
        "mqtt_password",
        "device_name",
        "lan_ip",
        "upload_host",
        "device_ip",
        "broker_port",
        "web_port",
        "upload_port",
        "upload_http_port",
        "upload_scheme",
        "discovery_prefix",
        "api_port",
        "mac",
        "log_level",
        "map_archive_keep",
    ):
        env = os.environ.get(key.upper())
        if env:
            opts[key] = env
    return opts


async def upload_server(
    fleet: Fleet, port: int, cert: str, key: str, data_dir: Path, lan_ip: str = "",
    http_port: int = 0, archive_keep: int = DEFAULT_ARCHIVE_KEEP,
) -> None:
    """HTTPS-/HTTP-Endpunkt, an den der Roboter Karten/Logs hochlaedt."""
    ulog = logging.getLogger("upload")
    root = data_dir / "uploads"

    @web.middleware
    async def upload_log(request: web.Request, handler):
        ulog.info(
            "-> %s %s von %s (%s Bytes, %s)",
            request.method,
            request.path_qs,
            request.remote,
            request.content_length,
            request.headers.get("User-Agent", "?"),
        )
        try:
            response = await handler(request)
        except Exception as exc:  # pragma: no cover
            ulog.warning("Upload-Fehler %s %s: %s", request.method, request.path_qs, exc)
            events.add(
                "upload_error",
                path=request.path,
                method=request.method,
                error=str(exc),
            )
            raise
        ulog.info("<- %s %s", response.status, request.path_qs)
        return response

    app = web.Application(client_max_size=uploads.MAX_UPLOAD, middlewares=[upload_log])

    async def upload(request: web.Request) -> web.Response:
        name = request.match_info["name"].replace("..", "_").lstrip("/")
        if name.strip("/") == "__selftest":
            return web.Response(text="ok")
        # Der Roboter prueft die Presigned-URL offenbar vor dem PUT mit einer
        # anderen Methode (GET/HEAD/OPTIONS). Frueher antwortete aiohttp dort
        # mit 405, worauf der Roboter den Upload abbrach.
        if request.method not in ("PUT", "POST"):
            ulog.info(
                "Upload-Probe %s %s (kein Body erwartet)", request.method, request.path_qs
            )
            return web.Response(
                text="ok", headers={"Allow": "PUT, POST, GET, HEAD, OPTIONS"}
            )
        target = root / name
        size = await uploads.receive(request, target)
        ulog.info("Upload gespeichert: %s (%d Bytes)", target, size)
        try:
            archived = archive_upload(data_dir, name, target, keep=archive_keep)
            if archived:
                ulog.info("Karte archiviert: %s", archived)
                events.add("map_archived", name=name, file=archived.name)
        except Exception as exc:  # Archiv darf den Upload nie scheitern lassen
            ulog.warning("Archivierung von %s fehlgeschlagen: %s", name, exc)
        try:
            slot = archive_target(name)
            device = fleet.get(slot[0]) if slot else None
            if device:
                if obstacles.remember_from_text(device.state_dir, target.read_text(errors="replace")):
                    ulog.info("Hindernisliste aus %s gespeichert", name)
        except Exception as exc:  # reine Zusatzfunktion
            ulog.warning("Hindernisse aus %s nicht gelesen: %s", name, exc)
        events.add("upload", name=name, size=size)
        return web.Response(text="ok")

    # Alle Methoden, damit GET/HEAD/OPTIONS-Probes nicht mit 405 abbrechen.
    routes = [
        "/iot/tmp/000000/{name:.*}",
        "/device-log/pack/000000/{name:.*}",
        "/upload/{name:.*}",
    ]
    app.add_routes([web.route("*", path, upload) for path in routes])
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)

    # Diagnose: Kommt der Roboter ueberhaupt per TLS an (sonst Firewall) und
    # bricht er den Handshake ab (z. B. Alert 48 unknown_ca / 42 bad_cert)?
    def _tls_hello(_sslobj, server_name, _ctx) -> None:
        ulog.info("TLS-Handshake eingehend (SNI=%s)", server_name)
        events.add("upload_tls", sni=server_name or "")

    def _tls_msg(_conn, direction, _version, content_type, _msg_type, data) -> None:
        if direction == "read" and int(content_type) == 21 and len(data) >= 2:
            ulog.warning("TLS-Alert vom Client: level=%d desc=%d", data[0], data[1])
            events.add("upload_tls_alert", level=data[0], desc=data[1])

    ctx.sni_callback = _tls_hello
    try:
        ctx._msg_callback = _tls_msg  # type: ignore[attr-defined]
    except Exception:  # pragma: no cover
        pass
    runner = web.AppRunner(app, access_log=ulog)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port, ssl_context=ctx)
    await site.start()
    ulog.info("HTTPS-Upload auf :%d", port)
    # Der HTTP-Client des Roboters prueft das Upload-Zertifikat gegen sein
    # oeffentliches CA-Bundle und bricht mit Alert 48 (unknown_ca) ab. Die
    # Dreame-eigene Kette wird nur fuer MQTT akzeptiert. Deshalb zusaetzlich
    # unverschluesselt im LAN.
    if http_port:
        await web.TCPSite(runner, "0.0.0.0", http_port).start()
        ulog.info("HTTP-Upload auf :%d", http_port)

    async def _put_once(url: str) -> tuple[bool, str]:
        try:
            timeout = aiohttp.ClientTimeout(total=8)
            connector = aiohttp.TCPConnector(ssl=False)
            async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
                async with session.put(url, data=b"selftest") as resp:
                    body = (await resp.text())[:40]
                    return resp.status == 200, f"HTTP {resp.status} {body}"
        except Exception as exc:
            return False, str(exc)

    async def _selftest() -> None:
        await asyncio.sleep(2)
        loopback = f"https://127.0.0.1:{port}/iot/tmp/000000/__selftest"
        ok, detail = await _put_once(loopback)
        ulog.info("Upload-Selbsttest (intern): %s (%s)", "ok" if ok else "FEHLER", detail)
        events.add("upload_selftest", target="intern", ok=ok, detail=detail)
        if lan_ip:
            public = f"https://{lan_ip}:{port}/iot/tmp/000000/__selftest"
            ok2, detail2 = await _put_once(public)
            ulog.info("Upload-Selbsttest (LAN-IP): %s (%s)", "ok" if ok2 else "FEHLER", detail2)
            events.add("upload_selftest", target="lan_ip", ok=ok2, detail=detail2)
            if not ok2:
                ulog.warning(
                    "Upload-Port %d ist über %s:%d nicht erreichbar – "
                    "Portmapping/Firewall prüfen, sonst kann der Roboter nichts hochladen",
                    port,
                    lan_ip,
                    port,
                )

    await _selftest()


async def _supervise(tasks: list[asyncio.Task], log: logging.Logger) -> int:
    """Wartet auf SIGTERM/SIGINT (Exitcode 0) oder den ersten Ausfall eines Dienstes (1).

    Ohne eigenen Handler ignoriert Python als Prozess 1 im Container SIGTERM.
    """
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            pass
    stopping = asyncio.create_task(stop.wait(), name="stop")
    pending = {stopping, *tasks}
    while not stopping.done():
        done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        failed = False
        for task in done - {stopping}:
            exc = task.exception()
            if exc:
                log.critical("Dienst '%s' ausgefallen, beende: %s", task.get_name(), exc,
                             exc_info=None if isinstance(exc, OSError) else exc)
                failed = True
        if failed:
            stopping.cancel()
            return 1
    log.info("Signal empfangen, beende")
    return 0


async def amain() -> int:
    opts = load_options()
    level = getattr(logging, str(opts.get("log_level", "info")).upper(), logging.INFO)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    log = logging.getLogger("main")

    data_dir = Path(os.environ.get("DATA_DIR", "/data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    # Testdateien aus dem Upload-Verzeichnis entfernen (nie als Karte ausliefern).
    for junk in ("__test", "__selftest"):
        try:
            (data_dir / "uploads" / junk).unlink()
        except OSError:
            pass
    partials = uploads.remove_partials(data_dir / "uploads")
    if partials:
        log.info("%d abgebrochene Uploads gelöscht", partials)
    cert = str(HERE / "certs" / "server_chain.pem")
    key = str(HERE / "certs" / "server.key")

    # Konfigurierte Werte haben Vorrang; sonst die zuletzt gelernte Identitaet
    # aus /data/device.json. So muessen Konto-/Geraetedaten nicht in der
    # Compose-Datei stehen und sind direkt nach dem Start bekannt.
    ident = load_identity(data_dir)
    region = str(opts.get("region") or ident.get("region") or "eu")
    if ident:
        log.info("Gespeicherte Geraete-Identitaet geladen (did=%s, Modell=%s)", ident.get("did"), ident.get("model"))
    broker_port = int(opts.get("broker_port") or 19973)
    web_port = int(opts.get("web_port") or 8099)
    upload_port = int(opts.get("upload_port") or 8443)
    upload_http_port = int(opts.get("upload_http_port") or 19980)
    upload_scheme = str(opts.get("upload_scheme") or "http").strip().lower()
    api_port = int(opts.get("api_port") or 13267)
    archive_keep = int(opts.get("map_archive_keep", DEFAULT_ARCHIVE_KEEP))  # 0 = Archiv aus
    lan_ip = str(opts.get("lan_ip") or "")
    # Optionaler Hostname fuer die Upload-URLs (statt der LAN-IP). Manche
    # Roboter-Firmware akzeptiert keine IP-basierten Presigned-URLs.
    upload_host = str(opts.get("upload_host") or "").strip() or lan_ip
    if upload_scheme == "https":
        upload_base = f"https://{upload_host}:{upload_port}" if upload_host else ""
    else:
        upload_base = f"http://{upload_host}:{upload_http_port}" if upload_host else ""

    def make_device(did: str, uid: str = "", model: str = "", region: str = "", state_dir: Path | None = None) -> Device:
        return Device(did, uid, model, region, publish=publish, upload_base=upload_base, data_dir=data_dir,  # type: ignore[arg-type]
                      state_dir=state_dir)

    def load_robot(did: str) -> Device:
        """Weiterer Roboter; Zustand unter /data/devices/<did>/, bekannt aus einem frueheren Lauf oder leer."""
        folder = data_dir / STATE_DIR / did
        known = load_identity(folder)
        return make_device(did, known.get("uid", ""), known.get("model", ""), known.get("region") or region, folder)

    broker: MqttBroker

    async def publish(topic: str, payload: str) -> int:
        return await broker.publish(topic, payload)

    # Der erste Roboter liegt direkt in /data (wie vor der Unterstuetzung mehrerer Roboter). Nennt die
    # Konfiguration einen anderen, ist dieser der Standard und bekommt sein eigenes Verzeichnis.
    # Ohne beides (Auto-Provisioning) kommen DID/UID/Modell aus CONNECT bzw. dev_start.
    wanted = str(opts.get("device_did") or "").strip()
    first = make_device(ident.get("did") or wanted or "unknown", ident.get("uid", ""), ident.get("model", ""),
                        ident.get("region", ""))
    if wanted in ("", "unknown", first.did):
        default = first
    elif valid_did(wanted):
        default = load_robot(wanted)
    else:
        log.warning("device_did %r ist ungültig und wird ignoriert", wanted)
        default = first
    default.uid = str(opts.get("device_uid") or default.uid)
    default.model = str(opts.get("device_model") or default.model or DEFAULT_MODEL)
    default.region = region if opts.get("region") else default.region or region
    first.model = first.model or DEFAULT_MODEL
    first.region = first.region or region

    fleet = Fleet(default, create=lambda did: wire(load_robot(did)))
    if first is not default:
        fleet.add(first)
    for known_did in saved_dids(data_dir):
        if fleet.get(known_did) is None:
            fleet.add(load_robot(known_did))
    relays: dict[Device, FrameRelay] = {}
    bridges: list[HaBridge] = []

    def wire(device: Device) -> Device:
        """Alles, was je Roboter einmal noetig ist: Name, Hindernisse, Kartenframes, Home Assistant."""
        device.name = device.named(str(opts.get("device_name") or "Dreame"))
        device.on_map_frame = lambda text: obstacles.remember_from_text(device.state_dir, text)
        relays[device] = FrameRelay(device)
        if opts.get("mqtt_host"):
            ha = HaBridge(device, opts, loop=asyncio.get_running_loop())
            bridges.append(ha)

            async def _on_state() -> None:
                ha.state_changed()

            device.listeners.append(_on_state)
            ha.start()
        return device

    for device in fleet:
        wire(device)

    async def map_transform(topic: str, payload: bytes) -> bytes:
        device = fleet.by_topic(topic) if "/status/" in topic else None
        return await relays[device].transform(payload) if device else payload

    async def on_publish(topic: str, payload: bytes) -> None:
        log.debug("%s %s", topic, payload[:400])
        device = fleet.by_topic(topic)
        if device is None:
            log.debug("Nachricht ohne bekannten Roboter: %s", topic)
            return
        await device.on_message(topic, payload)

    async def on_connect(client_id: str, username: str | None) -> None:
        # Nur der Roboter meldet sich als "device_<did>". Andere Clients
        # (z. B. die Tasshack-Integration) duerfen den Zustand nicht aendern.
        if not client_id.startswith("device_"):
            return
        device = fleet.connect(client_id[len("device_"):])
        if device is None:
            log.warning("Unbekannte Roboter-Kennung %r ignoriert", client_id)
            return
        log.info("Roboter verbunden: did=%s", device.did)
        device.save_identity()
        await device.set_online(True)

    async def on_disconnect(client_id: str, username: str | None) -> None:
        if not client_id.startswith("device_"):
            return
        log.info("Roboter getrennt: %s", client_id)
        device = fleet.get(client_id[len("device_"):])
        if device:
            await device.set_online(False)

    broker = MqttBroker(
        broker_port,
        cert,
        key,
        on_publish=on_publish,
        on_connect=on_connect,
        on_disconnect=on_disconnect,
        device_ip=str(opts.get("device_ip") or ""),
        transform=map_transform,
    )

    web_ui = Web(fleet, web_port, data_dir, clients_fn=broker.clients, version=VERSION)
    api = DreameApi(
        fleet,
        api_port,
        cert,
        key,
        data_dir,
        public_host=lan_ip,
        mac=str(opts.get("mac") or ""),
    )

    async def safe_upload() -> None:
        try:
            await upload_server(
                fleet, upload_port, cert, key, data_dir, lan_ip=lan_ip, http_port=upload_http_port,
                archive_keep=archive_keep,
            )
        except OSError as exc:
            log.warning("HTTPS-Upload auf :%d nicht verfügbar (%s) – Karten-Uploads bleiben aus", upload_port, exc)

    async def safe_api() -> None:
        try:
            await api.start()
        except OSError as exc:
            log.warning("Dreame-API auf :%d nicht verfügbar (%s)", api_port, exc)

    tasks = [
        asyncio.create_task(broker.start(), name="broker"),
        asyncio.create_task(web_ui.start(), name="web"),
        asyncio.create_task(safe_upload(), name="upload"),
        asyncio.create_task(safe_api(), name="api"),
        asyncio.create_task(uploads.clean_forever(data_dir / "uploads"), name="cleanup"),
    ]
    if upload_base:
        log.info("Upload-Basis: %s (Presigned-URLs mit index + OSS-Query)", upload_base)
    else:
        log.warning(
            "lan_ip ist leer – der Roboter bekommt keine Upload-URLs, "
            "die Karte kann nicht ankommen"
        )
    if opts.get("device_ip"):
        log.info("Roboter-IP-Filter: device_* nur von %s", opts["device_ip"])
    log.info("Dreame Local NG v%s", VERSION)
    log.info(
        "Bereit: Broker :%d, API :%d, Web :%d, Upload :%d, Discovery %s, Roboter: %s",
        broker_port,
        api_port,
        web_port,
        upload_port,
        "an" if bridges else "aus",
        ", ".join(d.did for d in fleet),
    )
    try:
        return await _supervise(tasks, log)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for device in fleet:
            device.save_map_path()
        # gleichzeitig: jede Abmeldung wartet bis zu 1 s auf den Broker von Home Assistant
        await asyncio.gather(*(asyncio.to_thread(ha.stop) for ha in bridges), return_exceptions=True)
        log.info("Beendet")


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(amain()))
    except KeyboardInterrupt:
        pass
