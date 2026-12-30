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
import robot_actions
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


@web.middleware
async def no_cache(request: web.Request, handler):
    response = await handler(request)
    # Dateien der Oberflaeche darf der Browser behalten, muss aber jedes Mal nachfragen (ETag, 304):
    # nach einem Update passen Seite und Module sofort zusammen.
    static = request.path.startswith("/static/")
    response.headers["Cache-Control"] = "no-cache" if static else "no-store, max-age=0"
    return response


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
            middlewares=[ingress_middleware, no_cache],
        )
        for page, (path, *_) in webui.PAGES.items():
            self.app.router.add_get(path, self._page_handler(webui.render(page)))
        self.app.router.add_static("/static", webui.STATIC)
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

    @staticmethod
    def _page_handler(html: str):
        async def handler(_request: web.Request) -> web.Response:
            return web.Response(text=html, content_type="text/html")
        return handler

    def robot(self, did: str = "") -> Robot:
        """Roboter zur ID, ohne ID der erste. Eine unbekannte ID gilt nie als der erste (404)."""
        dev = self.fleet.get(did) if did else self.fleet.default
        if dev is None:
            raise web.HTTPNotFound(content_type="application/json", text=json.dumps(
                {"ok": False, "code": "unknown_robot", "error": f"Roboter {did} ist nicht bekannt"}))
        if dev not in self._robots:
            self._robots[dev] = Robot(dev, self.data_dir)
        return self._robots[dev]

    def _of(self, request: web.Request) -> Robot:
        return self.robot(request.query.get("did", ""))

    async def state(self, request: web.Request) -> web.Response:
        dev = self._of(request).dev
        snap = dev.snapshot()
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
    async def rooms_data(self, request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(self._of(request).maps.rooms_view, request.query.get("view")))

    async def robot_data(self, request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(self._of(request).maps.robot_view, request.query.get("view")))

    async def pathfit(self, request: web.Request) -> web.Response:
        return web.json_response(await asyncio.to_thread(self._of(request).maps.path_fit_view, request.query.get("view")))

    async def map_png(self, request: web.Request) -> web.Response:
        q = request.query
        body = await asyncio.to_thread(self._of(request).maps.png, q.get("view"), q.get("hidden") == "1")
        if body is None:
            raise web.HTTPNotFound()
        return web.Response(body=body, content_type="image/png")

    async def room_action(self, request: web.Request) -> web.Response:
        return web.json_response(await self._of(request).rooms.run(await request.json()))

    async def shortcuts_data(self, request: web.Request) -> web.Response:
        robot = self._of(request)
        rooms = await asyncio.to_thread(robot.maps.room_names_view)
        return web.json_response({**await robot.shortcuts.overview(), "rooms": rooms})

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
        target.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        with target.open("wb") as f:
            async for chunk in request.content.iter_chunked(65536):
                f.write(chunk)
                size += len(chunk)
        log.info("Upload gespeichert: %s (%d Bytes)", target, size)
        return web.Response(text="ok")
