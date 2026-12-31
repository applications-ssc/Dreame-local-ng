"""Web-UI / REST-API (HA-Ingress oder direkt auf Port 8099).

Nur HTTP: Seiten kommen aus ``webui``, Kartendaten aus ``mapmodel``, Befehle an den Roboter aus
``robot_actions``.
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from aiohttp import web

import events
from device import Device, ERROR_IMAGES, ERROR_IMAGE_DIR
import backups
from fleet import Fleet
import mapcheck
from mapmodel import MapModel
from problem import Problem, failure
import robot_actions
import uploads
import webui

log = logging.getLogger("web")


@web.middleware
async def ingress_middleware(request: web.Request, handler):
    """HA-Ingress stellt /api/hassio_ingress/<token>/... voran."""
    path = request.path
    if path.startswith("/api/hassio_ingress/"):
        parts = path.split("/", 4)
        rest = "/" + (parts[4] if len(parts) > 4 else "")
        request = request.clone(rel_url=request.rel_url.with_path(rest))
    return await handler(request)


async def cache_header(request: web.Request, response: web.StreamResponse) -> None:
    """Dateien unter /static tragen einen Hash im Namen und aendern sich nie; index.html nennt immer die aktuellen.

    Erst beim Senden, weil aiohttp fehlende Dateien erst dann als 404 meldet.
    """
    static = request.path.startswith("/static/") and response.status < 400
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if static else "no-store, max-age=0"


class Robot:
    """Ein Roboter aus Sicht der Web-UI: Zustand, Karten und Aktionen."""

    def __init__(self, device: Device, data_dir: Path) -> None:
        self.dev = device
        self.maps = MapModel(device, data_dir, device.state_dir)
        self.rooms = robot_actions.RoomActions(device, self.maps)
        self.shortcuts = robot_actions.ShortcutActions(device, device.state_dir)


class Web:
    def __init__(
        self,
        robots: Device | Fleet,
        port: int = 8099,
        data_dir: Path | None = None,
        clients_fn=None,
        version: str = "",
    ) -> None:
        self.fleet = Fleet.of(robots)
        self._robots: dict[Device, Robot] = {}
        self.clients_fn = clients_fn
        self.version = version
        self.port = port
        self.data_dir = data_dir or Path("/data")
        self.app = web.Application(
            client_max_size=512 * 1024 * 1024,
            middlewares=[ingress_middleware],
        )
        self.app.on_response_prepare.append(cache_header)
        for path in webui.PATHS:
            self.app.router.add_get(path, self.page)
        if webui.STATIC.is_dir():
            self.app.router.add_static("/static", webui.STATIC)
        else:
            log.error("Web-UI fehlt: %s", webui.MISSING.splitlines()[0])
        self.app.add_routes(
            [
                web.get("/api/state", self.state),
                web.get("/api/uploads", self.uploads),
                web.get("/api/diagnostics", self.diagnostics),
                web.get("/api/mapcheck", self.mapcheck),
                web.get("/api/shortcuts", self.shortcuts_data),
                web.post("/api/shortcuts/action", self.shortcuts_action),
                web.get("/api/backups", self.backups_data),
                web.get("/api/backup_image", self.backup_image),
                web.get("/api/rooms", self.rooms_data),
                web.get("/api/robot", self.robot_data),
                web.get("/api/pathfit", self.pathfit),
                web.get("/api/map.png", self.map_png),
                web.get("/api/error_image/{code:\\d+}", self.error_image),
                web.post("/api/rooms/action", self.room_action),
                web.post("/api/command", self.command),
                web.put("/upload/{name:.*}", self.upload),
            ]
        )

    async def start(self) -> None:
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", self.port)
        await site.start()
        log.info("Web-UI auf :%d", self.port)

    async def page(self, _request: web.Request) -> web.Response:
        html = webui.index()
        if html is None:
            return web.Response(status=503, text=webui.MISSING)
        return web.Response(text=html, content_type="text/html")

    def robot(self, did: str = "") -> Robot:
        """Roboter zur ID, ohne ID der erste. Eine unbekannte ID gilt nie als der erste (404)."""
        dev = self.fleet.get(did) if did else self.fleet.default
        if dev is None:
            raise web.HTTPNotFound(content_type="application/json", text=json.dumps(
                failure(Problem("unknown_robot", f"Roboter {did} ist nicht bekannt", did=did))))
        if dev not in self._robots:
            self._robots[dev] = Robot(dev, self.data_dir)
        return self._robots[dev]

    def _of(self, request: web.Request) -> Robot:
        return self.robot(request.query.get("did", ""))

    async def state(self, request: web.Request) -> web.Response:
        dev = self._of(request).dev
        snap = dev.snapshot(props=request.query.get("props") != "0")
        snap["version"] = self.version
        online = {d.did: d.online for d in self.fleet}
        if self.clients_fn:
            # Online-Status direkt aus den aktiven MQTT-Sessions ableiten,
            # damit eine verspaetete alte Session ihn nicht dauerhaft kippt.
            clients = self.clients_fn()
            ids = {c.get("client_id") for c in clients}
            online = {did: f"device_{did}" in ids for did in online}
            snap["online"] = online[dev.did]
            snap["clients"] = clients
        snap["robots"] = [{"did": d.did, "name": d.name, "model": d.model, "online": online[d.did]} for d in self.fleet]
        return web.json_response(snap)

    async def uploads(self, request: web.Request) -> web.Response:
        root = self.data_dir / "uploads"
        files = []
        if root.exists():
            for p in root.rglob("*"):
                if p.is_file():
                    st = p.stat()
                    files.append({"name": str(p.relative_to(root)), "size": st.st_size,
                                  "mtime": int(st.st_mtime)})
        files.sort(key=lambda x: x["mtime"], reverse=True)
        return web.json_response({"uploads": files, "log": str(self.data_dir / "api.log")})

    async def diagnostics(self, request: web.Request) -> web.Response:
        root = self.data_dir / "uploads"
        uploads = []
        if root.exists():
            for p in root.rglob("*"):
                if p.is_file():
                    st = p.stat()
                    uploads.append({"name": str(p.relative_to(root)), "size": st.st_size,
                                    "mtime": int(st.st_mtime)})
        uploads.sort(key=lambda x: x["mtime"], reverse=True)
        clients = self.clients_fn() if self.clients_fn else []
        return web.json_response({"clients": clients, "events": events.all(), "uploads": uploads})

    async def mapcheck(self, request: web.Request) -> web.Response:
        """Prueft den zuletzt hochgeladenen Kartenblob (Format/Header)."""
        root = self.data_dir / "uploads"
        dev = self._of(request).dev
        name = request.query.get("name") or str((dev.upload_root() / "9").relative_to(root))
        return web.json_response(await asyncio.to_thread(mapcheck.check, root, name,
                                                   dev.map_path_full or dev.map_path))

    async def backups_data(self, request: web.Request) -> web.Response:
        items = await asyncio.to_thread(backups.list_backups, self.data_dir, self._of(request).dev.did)
        return web.json_response(items)

    async def backup_image(self, request: web.Request) -> web.Response:
        q = request.query
        body = await asyncio.to_thread(
            backups.read_image, self.data_dir, self._of(request).dev.did,
            q.get("slot", ""), q.get("file", ""), q.get("member", ""),
        )
        if body is None:
            raise web.HTTPNotFound()
        return web.Response(body=body, content_type="image/png")

    # ------------------------------------------------------------ Karte und Raeume
    @staticmethod
    def _view(request: web.Request) -> tuple[str | None, int | None]:
        """Ansicht und gewaehlte Karte (``map``); ein unlesbarer Wert gilt als unbekannte Karte."""
        wanted = request.query.get("map")
        try:
            return request.query.get("view"), int(wanted) if wanted else None
        except ValueError:
            return request.query.get("view"), -1

    async def rooms_data(self, request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(self._of(request).maps.rooms_view, *self._view(request)))

    async def robot_data(self, request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(self._of(request).maps.robot_view, *self._view(request)))

    async def pathfit(self, request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(self._of(request).maps.path_fit_view, *self._view(request)))

    async def map_png(self, request: web.Request) -> web.Response:
        view, map_id = self._view(request)
        body = await asyncio.to_thread(self._of(request).maps.png, view, request.query.get("hidden") == "1", map_id)
        if body is None:
            raise web.HTTPNotFound()
        return web.Response(body=body, content_type="image/png")

    async def room_action(self, request: web.Request) -> web.Response:
        return web.json_response(await self._of(request).rooms.run(await request.json()))

    async def shortcuts_data(self, request: web.Request) -> web.Response:
        robot = self._of(request)
        rooms = await asyncio.to_thread(robot.maps.shortcuts_view)
        return web.json_response({**await robot.shortcuts.overview(), **rooms})

    async def shortcuts_action(self, request: web.Request) -> web.Response:
        return web.json_response(await self._of(request).shortcuts.run(await request.json()))

    async def command(self, request: web.Request) -> web.Response:
        body, status = await robot_actions.command(self._of(request).dev, await request.json())
        return web.json_response(body, status=status)

    async def error_image(self, request: web.Request) -> web.Response:
        code = int(request.match_info["code"])
        if code not in ERROR_IMAGES:
            raise web.HTTPNotFound()
        body = await asyncio.to_thread((ERROR_IMAGE_DIR / f"{code}.png").read_bytes)
        return web.Response(body=body, content_type="image/png",
                            headers={"Cache-Control": "public, max-age=86400"})

    async def upload(self, request: web.Request) -> web.Response:
        name = request.match_info["name"].replace("..", "_")
        target = self.data_dir / "uploads" / name
        size = await uploads.receive(request, target)
        log.info("Upload gespeichert: %s (%d Bytes)", target, size)
        return web.Response(text="ok")
