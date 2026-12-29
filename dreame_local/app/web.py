"""Web-UI / REST-API (HA-Ingress oder direkt auf Port 8099)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import zlib
from pathlib import Path
from typing import Any

from aiohttp import web

import events
from device import (Device, ERROR_IMAGES, ERROR_IMAGE_DIR, WETNESS_MODELS, WETNESS_VALUES, wetness_name,
                    list_archive, mode_values, upload_root)
import backups
import mapblob
import mapcheck
import obstacles
import mapactions
import roomattrs
import shortcuts
import webui
from cleanset import CleansetEdits
from fsutil import write_atomic
from mapstore import MapStore
from mapview import floor_kinds, from_frame_map, map_markers, path_points, render_png, robot_marker, room_bboxes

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


class Web:
    def __init__(
        self,
        device: Device,
        port: int = 8099,
        data_dir: Path | None = None,
        clients_fn=None,
        version: str = "",
    ) -> None:
        self.dev = device
        self.clients_fn = clients_fn
        self.version = version
        self.port = port
        self.data_dir = data_dir or Path("/data")
        # Decodierte Karte nur neu berechnen, wenn sich die Dateien aendern.
        self._map_sig: tuple | None = None
        self._map_item: dict | None = None
        self._maps = getattr(device, "maps", None) or MapStore(
            lambda: upload_root(self.data_dir, device.uid, device.did))
        self._cleanset_edits = CleansetEdits(self.data_dir)
        self._cleanset_lock = asyncio.Lock()
        self._live_text: str = ""
        self._live_decoded = None
        self._live_view_sig: tuple | None = None
        self._live_view_item: dict | None = None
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

    async def state(self, request: web.Request) -> web.Response:
        snap = self.dev.snapshot()
        snap["version"] = self.version
        if self.clients_fn:
            # Online-Status direkt aus den aktiven MQTT-Sessions ableiten,
            # damit eine verspaetete alte Session ihn nicht dauerhaft kippt.
            clients = self.clients_fn()
            snap["online"] = any(
                str(c.get("client_id", "")).startswith("device_") for c in clients
            )
            snap["clients"] = clients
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
        name = request.query.get("name") or str((self.dev.upload_root() / "9").relative_to(root))
        return web.json_response(await asyncio.to_thread(mapcheck.check, root, name, self.dev.map_path))

    # ---------------------------------------------------------- Raum-Editor
    _decode_map_text = staticmethod(mapblob.decode_map_text)

    def _load_live_view(self, root):
        """Neuester Karten-Frame des Roboters aus Slot 0/1 (Live-Karte), auch wenn er nicht in Slot 9 steht.

        Nach einer Kartierung auf einer neuen Etage ist die Karte nur hier zu finden, bis der Roboter
        sie speichert. Nur I-Frames mit Pixelbereich; Slots 2 bis 6 (P-Frames) zaehlen nicht.
        """
        sig: list = [str(root)]
        for name in ("0", "1"):
            try:
                st = (root / name).stat()
                sig.append((name, st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((name, None))
        sig_t = tuple(sig)
        if sig_t == self._live_view_sig:
            return self._live_view_item
        best = None
        for name in ("0", "1"):
            path = root / name
            try:
                if not path.is_file():
                    continue
                decoded = self._decode_map_text(path.read_text(errors="replace"))
                if not decoded:
                    continue
                raw, width, height, info = decoded
                if width <= 0 or height <= 0 or raw[4] != ord("I"):
                    continue
                if info.get("fsm") == 1:
                    # Live-Frames nutzen die frame_map-Kodierung (Raum = id << 2); auf das Format der
                    # gespeicherten Karte zurueckrechnen, damit Bild und Raumboxen stimmen.
                    end = 27 + width * height
                    raw = bytes(raw[:27]) + from_frame_map(bytes(raw[27:end])) + bytes(raw[end:])
                item = {
                    "raw": raw, "width": width, "height": height, "info": info,
                    "map_id": int.from_bytes(raw[0:2], "little"),
                    "grid": int.from_bytes(raw[17:19], "little") or 50,
                    "origin": info.get("origin") or [
                        int.from_bytes(raw[23:25], "little", signed=True),
                        int.from_bytes(raw[25:27], "little", signed=True),
                    ],
                    "name": "live:" + name, "mtime": path.stat().st_mtime, "live": True,
                }
                if best is None or item["mtime"] > best["mtime"]:
                    best = item
            except Exception:
                continue
        self._live_view_sig, self._live_view_item = sig_t, best
        return best

    def _live_summary(self) -> dict:
        """Kurzinfo zur Live-Karte fuer die Kartenauswahl (ohne Kartendaten)."""
        m = self._load_map("live")
        if not m:
            return {"available": False}
        info = m.get("info") or {}
        try:
            curid = int(info.get("curid")) if info.get("curid") not in (None, "") else None
        except (TypeError, ValueError):
            curid = None
        return {"available": True, "curid": curid, "map_id": m["map_id"],
                "complete": info.get("completeFlag"), "width": m["width"], "height": m["height"]}

    def _resolve_view(self, requested: str | None) -> str:
        """``live`` oder ``saved``. ``auto``: Live-Karte nur, wenn die aktuelle Karte nicht in Slot 9 steht."""
        if requested == "saved" or not self._load_map("live"):
            return "saved"
        if requested == "live":
            return "live"
        return "saved" if self._maps.current_is_saved() else "live"

    def _load_map(self, view: str = "saved"):
        root = upload_root(self.data_dir, self.dev.uid, self.dev.did)
        if view == "live":
            return self._load_live_view(root)
        sig: list = [str(root)]
        for name in ("9", "9.frame"):
            try:
                st = (root / name).stat()
                sig.append((name, st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((name, None))
        live = self.dev.props.get("6.1")
        if not any(e[1] for e in sig[1:]):
            sig.append(("live", live if isinstance(live, str) else ""))
        sig_t = tuple(sig)
        if sig_t == self._map_sig and self._map_item is not None:
            return self._map_item
        item = self._load_map_uncached()
        self._map_sig, self._map_item = sig_t, item
        return item

    def _decode_live(self, text: str):
        """Live-Frame decodieren; der letzte Frame wird zwischengespeichert."""
        if text != self._live_text:
            self._live_decoded = self._decode_map_text(text)
            self._live_text = text
        return self._live_decoded

    def _load_map_uncached(self):
        best = None
        active = self._maps.active()
        if active:
            raw, width, height, info = active.decoded
            best = {
                "raw": raw, "width": width, "height": height, "info": info,
                "map_id": active.map_id,
                "grid": int.from_bytes(raw[17:19], "little") or 50,
                "origin": info.get("origin") or [
                    int.from_bytes(raw[23:25], "little", signed=True),
                    int.from_bytes(raw[25:27], "little", signed=True),
                ],
                "name": active.source, "mtime": active.mtime,
            }
        if best is None:
            live = self.dev.props.get("6.1")
            if isinstance(live, str) and live:
                decoded = self._decode_map_text(live)
                if decoded:
                    raw, width, height, info = decoded
                    best = {
                        "raw": raw, "width": width, "height": height, "info": info,
                        "map_id": int.from_bytes(raw[0:2], "little"),
                        "grid": int.from_bytes(raw[17:19], "little") or 50,
                        "origin": info.get("origin") or [0, 0],
                        "name": "live", "mtime": zlib.crc32(live.encode()),
                    }
        return best

    def _room_names(self) -> dict[str, str]:
        try:
            data = json.loads((self.data_dir / "room_names.json").read_text())
            return {str(k): str(v) for k, v in data.items()}
        except Exception:
            return {}

    def _save_room_name(self, room_id: int, name: str) -> None:
        names = self._room_names()
        names[str(room_id)] = name
        try:
            write_atomic(self.data_dir / "room_names.json", json.dumps(names, ensure_ascii=False))
        except OSError:
            pass

    def _marker_info(self, info, map_id=None):
        """Kartenlisten-JSON; fehlt dort ``ai_obstacle``, wird es aus einem Frame ergaenzt.

        Annahme: Tasshack liest ``ai_obstacle`` aus dem Frame-JSON (Live-Karte). Reihenfolge:
        Frame Slot 0/1, Live-Frame (Property 6.1), dann archivierte Frames (Slot 0/1, die
        neuesten ``ARCHIVE_SCAN``). Es zaehlt der erste Frame mit nicht leerer Liste; ist die
        Karten-ID bekannt, muss sie mit der des Frames uebereinstimmen.
        """
        self._obstacle_source = "map" if info.get("ai_obstacle") else None
        if self._obstacle_source:
            return info
        found, source = None, None
        for slot, frame in self._frames(self.ALL_SLOTS):
            if frame.get("ai_obstacle"):
                found, source = frame["ai_obstacle"], f"frame_{slot}"
                break
        if not found:
            live = self.dev.props.get("6.1")
            dec = self._decode_live(live) if isinstance(live, str) and live else None
            if dec and dec[3].get("ai_obstacle") and (
                    map_id is None or int.from_bytes(dec[0][0:2], "little") == map_id):
                found, source = dec[3]["ai_obstacle"], "live"
        if not found:
            found, source = self._archived_obstacles(map_id)
        if found:
            try:
                obstacles.save(self.data_dir, map_id, found)
            except Exception:
                pass
        else:
            saved = obstacles.load(self.data_dir, map_id)
            if saved:
                found, source = saved["ai_obstacle"], f"saved@{saved.get('saved_at')}"
        self._obstacle_source = source
        return {**info, "ai_obstacle": found} if found else info

    ARCHIVE_SCAN = 20

    def _archived_obstacles(self, map_id):
        """Neueste archivierte Frame-Liste mit Hindernissen: (Liste, Quelle) oder (None, None)."""
        did = self.dev.did
        sig = []
        for slot in self.ALL_SLOTS:
            files = list_archive(self.data_dir, did, slot)[-self.ARCHIVE_SCAN:]
            sig.append((slot, tuple(f.name for f in files)))
        sig = (map_id, tuple(sig))
        if getattr(self, "_arch_sig", None) == sig:
            return self._arch_val
        best = (None, None, "")
        scanned = 0
        for slot, names in sig[1]:
            folder = self.data_dir / "map_archive" / str(did) / slot
            for name in reversed(names):
                scanned += 1
                try:
                    dec = self._decode_map_text((folder / name).read_text(errors="replace"))
                except Exception:
                    dec = None
                if not dec or not dec[3].get("ai_obstacle"):
                    continue
                if map_id is not None and int.from_bytes(dec[0][0:2], "little") != map_id:
                    continue
                if name > best[2]:
                    best = (dec[3]["ai_obstacle"], f"archive_{slot}/{name}", name)
                break
        self._arch_sig, self._arch_val = sig, (best[0], best[1])
        self._arch_scanned = scanned
        return self._arch_val

    ALL_SLOTS = tuple(str(i) for i in range(10)) + ("9.frame",)

    def _frames(self, slots=("0", "1")):
        """[(Slot, JSON-Teil)] der Frames in den Slots, neuester zuerst; fehlende Slots entfallen."""
        root = upload_root(self.data_dir, self.dev.uid, self.dev.did)
        cache = self.__dict__.setdefault("_frame_cache", {})
        found = []
        for name in slots:
            try:
                st = (root / name).stat()
            except OSError:
                continue
            key = (st.st_mtime_ns, st.st_size)
            hit = cache.get(name)
            if hit is None or hit[0] != key:
                value = {}
                try:
                    decoded = self._decode_map_text((root / name).read_text(errors="replace"))
                    if decoded and isinstance(decoded[3], dict):
                        value = decoded[3]
                except Exception:
                    value = {}
                hit = cache[name] = (key, value)
            found.append((st.st_mtime_ns, name, hit[1]))
        found.sort(key=lambda x: x[0], reverse=True)
        return [(n, v) for _t, n, v in found]

    def _frame_json(self):
        """JSON-Teil des neuesten Live-/Protokoll-Frames (Slot 0 oder 1); {} wenn keiner da ist."""
        frames = self._frames()
        return frames[0][1] if frames else {}

    @staticmethod
    def _shape(value):
        """Nur Typen und Laengen, keine Werte (fuer die Diagnose)."""
        if isinstance(value, list):
            first = value[0] if value else None
            if isinstance(first, list):
                first = {"type": "list", "len": len(first), "types": [type(v).__name__ for v in first][:12]}
            else:
                first = Web._shape(first) if value else None
            return {"type": "list", "len": len(value), "first": first}
        if isinstance(value, dict):
            return {"type": "dict", "len": len(value), "keys": sorted(map(str, value))[:12]}
        return {"type": type(value).__name__}

    def _cleanset(self):
        """cleanset aus dem neuesten Live-/Protokoll-Frame samt bestaetigten Aenderungen, die er noch
        nicht enthaelt; None, wenn keiner da ist."""
        frames = self._frames()
        if not frames:
            return None
        slot, info = frames[0]
        try:
            stamp = (upload_root(self.data_dir, self.dev.uid, self.dev.did) / slot).stat().st_mtime
        except OSError:
            stamp = 0.0
        return self._cleanset_edits.merge(info.get("cleanset"), self._cleanset_key(), stamp)

    def _cleanset_key(self) -> str:
        """Raum-IDs gelten nur innerhalb einer Karte (auch einer noch ungespeicherten: ``curr_id``)."""
        active = self._maps.active()
        return f"{self.dev.did}/{self._maps.listing()[1] or (active.map_id if active else 0)}"

    def _room_list(self, m):
        raw, width, height = m["raw"], m["width"], m["height"]
        origin_x, origin_y = m["origin"][0], m["origin"][1]
        grid = m["grid"] or 50
        # Raumnamen gehoeren zur gespeicherten Karte; fuer die Live-Karte einer anderen Etage waeren sie falsch.
        names = {} if m.get("live") else self._room_names()
        img = raw[27:27 + width * height]
        bboxes = m.get("_bboxes")
        if bboxes is None:
            bboxes = m["_bboxes"] = room_bboxes(img, width, height)
        palette = ['#4c78a8', '#f58518', '#54a24b', '#b279a2', '#72b7b2', '#e45756', '#9d755d', '#bab0ac']
        try:
            attrs = roomattrs.room_attributes(m.get("info") or {}, self._cleanset())
        except Exception:
            attrs = {}
        hidden = set(mapactions.hidden_rooms(m.get("info")))
        rooms = []
        for rid, b in sorted(bboxes.items()):
            # Rohbild ist von unten nach oben gespeichert; die Integration
            # rendert mit y = height - 1 - raw_y. Fuer die Anzeige und die
            # Klickkoordinaten muessen wir genauso spiegeln.
            display_bbox = [b[0], height - 1 - b[3], b[2], height - 1 - b[1]]
            rooms.append({
                "id": rid,
                "attrs": attrs.get(rid) or {},
                "hidden": rid in hidden,
                "nei": mapactions.neighbor_ids(m.get("info"), rid),
                "name": names.get(str(rid)) or (attrs.get(rid) or {}).get("name") or f"Raum {rid}",
                "color": palette[(rid - 1) % len(palette)],
                "bbox": display_bbox,
                "center": [(display_bbox[0] + display_bbox[2]) / 2, (display_bbox[1] + display_bbox[3]) / 2],
                "map_bbox": [
                    origin_x + b[0] * grid, origin_y + b[1] * grid,
                    origin_x + b[2] * grid, origin_y + b[3] * grid,
                ],
            })
        return rooms

    def _map_png(self, m, show_hidden: bool = False) -> bytes:
        """Kartenbild; ausgeblendete Raeume (``delsr``) erscheinen darin als unbekannt."""
        hidden = [] if show_hidden else mapactions.hidden_rooms(m.get("info"))
        try:
            floors = floor_kinds(roomattrs.room_attributes(m.get("info") or {}))
        except Exception:
            floors = {}
        key = ("_png_all" if not hidden else "_png_" + ",".join(map(str, sorted(hidden)))) \
            + "|" + ",".join(f"{k}{v}" for k, v in sorted(floors.items()))
        cache = m.setdefault("_pngs", {})
        png = cache.get(key)
        if png is None:
            if len(cache) > 4:
                cache.clear()
            png = cache[key] = render_png(
                m["raw"][27:27 + m["width"] * m["height"]], m["width"], m["height"], hidden=hidden, floors=floors)
        return png

    def _saved_maps(self) -> dict:
        entries, curr = self._maps.listing()
        items = mapactions.map_infos(entries)
        return {"ids": [i["id"] for i in items], "current": curr, "items": items}

    def _robot_and_path(self, m):
        """Roboterposition (Kopf des letzten Live-Frames) und gefahrene Spur in Bildpixeln."""
        origin, grid, height = m["origin"], m["grid"] or 50, m["height"]
        live = self.dev.props.get("6.1")
        robot = robot_marker(mapblob.frame_robot(live) if isinstance(live, str) else None, origin, grid, height)
        raw_path = getattr(self.dev, "map_path", "")
        path = path_points(raw_path, origin, grid, height) if isinstance(raw_path, str) else []
        return robot, path

    async def robot_data(self, request: web.Request) -> web.Response:
        """Leichtgewichtig fuer schnelles Nachfuehren der Roboterposition waehrend der Reinigung."""
        view = await asyncio.to_thread(self._resolve_view, request.query.get("view"))
        m = await asyncio.to_thread(self._load_map, view)
        if not m:
            return web.json_response({"ok": False, "error": "keine Kartendaten gefunden"})
        robot, path = self._robot_and_path(m)
        return web.json_response({"ok": True, "map_id": m["map_id"], "robot": robot, "path": path})

    async def rooms_data(self, request: web.Request) -> web.Response:
        view = await asyncio.to_thread(self._resolve_view, request.query.get("view"))
        m = await asyncio.to_thread(self._load_map, view)
        if not m:
            return web.json_response({"ok": False, "error": "keine Kartendaten gefunden"})
        robot, path = self._robot_and_path(m)
        return web.json_response({
            "ok": True,
            "map_id": m["map_id"],
            "width": m["width"],
            "height": m["height"],
            "origin": m["origin"],
            "grid": m["grid"],
            "view": view,
            "live": await asyncio.to_thread(self._live_summary),
            "map_angle": None if m.get("live") else next(
                (x["angle"] for x in self._saved_maps()["items"] if x["id"] == m["map_id"]), None),
            "map_name": "" if m.get("live") else next(
                (x["name"] for x in self._saved_maps()["items"] if x["id"] == m["map_id"] and x["name"]), ""),
            "source": m["name"],
            "mtime": int(m["mtime"]),
            "rooms": self._room_list(m),
            "room_types": {str(k): v for k, v in roomattrs.SEGMENT_TYPES.items()},
            "maps": self._saved_maps(),
            "zones": m["info"].get("vw") or {},
            "robot": robot,
            "markers": map_markers(m["raw"], self._marker_info(m["info"], m.get("map_id")), m["origin"], m["grid"], m["height"]),
            "path": path,
            # Nur Schluesselnamen (keine Werte): zeigt, in welchem Teil welche Kartenfelder liegen.
            "json_keys": {"map": sorted(m["info"]), "frame": sorted(self._frame_json())},
            "obstacle_source": getattr(self, "_obstacle_source", None),
            "frame_shapes": {slot: {k: self._shape(v) for k, v in fr.items()
                                    if isinstance(v, (list, dict))} for slot, fr in self._frames()},
            # Slots (Datei im Upload-Ordner), in denen ``ai_obstacle`` vorkommt: nur Form.
            "obstacle_shape": {
                "map": self._shape(m["info"].get("ai_obstacle")),
                **{f"slot_{slot}": self._shape(fr.get("ai_obstacle"))
                   for slot, fr in self._frames(self.ALL_SLOTS) if "ai_obstacle" in fr},
            },
            "slots_present": [slot for slot, _fr in self._frames(self.ALL_SLOTS)],
        })

    # ------------------------------------------------------------ Raumlisten
    def _sc_wetness(self) -> dict[str, int] | None:
        return dict(WETNESS_VALUES) if self.dev.model in WETNESS_MODELS else None

    def _sc_modes(self) -> dict[str, int]:
        return mode_values(self.dev.model)

    def _sc_snapshot_path(self) -> Path:
        return self.data_dir / "shortcuts.json"

    def _sc_load_snapshot(self) -> list[dict]:
        try:
            data = json.loads(self._sc_snapshot_path().read_text())
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _sc_save_snapshot(self, items: list[dict]) -> None:
        """Kopie fuer die Anzeige ohne Roboter; die Wahrheit bleibt der Roboter."""
        try:
            write_atomic(self._sc_snapshot_path(), json.dumps(items, ensure_ascii=False))
        except OSError as exc:
            log.warning("Raumlisten-Kopie nicht gespeichert: %s", exc)

    async def _sc_call(self, cmd: str, params: dict | None = None) -> Any:
        return await self.dev.send("action", shortcuts.action_params(self.dev.did, cmd, params), timeout=15)

    async def _sc_read(self) -> list[dict]:
        """Liste und Details vom Roboter (GET_COMMANDS, GET_COMMAND_BY_ID)."""
        res = await self._sc_call("GET_COMMANDS")
        if isinstance(res, dict) and res.get("code") not in (0, None):
            raise RuntimeError(f"Roboter hat GET_COMMANDS abgelehnt (Code {res.get('code')})")
        value = shortcuts.out_value(res)
        if value is None:
            value = self.dev.props.get(f"{shortcuts.SIID}.{shortcuts.PROP_PIID}")
        items = shortcuts.parse_list(value)
        wet, modes = self._sc_wetness(), self._sc_modes()
        for item in items:
            try:
                det = await self._sc_call("GET_COMMAND_BY_ID", {"id": item["id"]})
                tasks = shortcuts.parse_tasks(shortcuts.out_value(det))
                view = shortcuts.tasks_to_rooms(tasks)
                item["rooms"] = shortcuts.rooms_to_ui(view, mode_values=modes, wetness=wet)
                item["stages"] = view["stages"]
                item["editable"] = view["editable"]
                item["extra"] = any(r["extra"] for r in item["rooms"])
            except Exception as exc:
                item.update(rooms=[], stages=0, editable=False, detail_error=str(exc))
        return items

    async def shortcuts_data(self, request: web.Request) -> web.Response:
        wet, modes = self._sc_wetness(), self._sc_modes()
        m = await asyncio.to_thread(self._load_map)
        rooms = [{"id": r["id"], "name": r["name"], "color": r["color"], "hidden": r["hidden"]} for r in self._room_list(m)] if m else []
        options = {
            "suction": list(shortcuts.SUCTION_LEVELS),
            "water": list(shortcuts.WATER_LEVELS),
            "modes": [k.lower() for k in modes],
            "wetness": bool(wet),
        }
        try:
            items = await self._sc_read()
            await asyncio.to_thread(self._sc_save_snapshot, items)
            return web.json_response({"ok": True, "items": items, "rooms": rooms, "options": options})
        except Exception as exc:
            log.warning("Raumlisten lesen fehlgeschlagen: %s", exc)
            cached = await asyncio.to_thread(self._sc_load_snapshot)
            return web.json_response({"ok": False, "error": str(exc), "cached": bool(cached), "items": cached,
                                      "rooms": rooms, "options": options})

    async def shortcuts_action(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = str(body.get("action") or "")
        try:
            if action == "start":
                sid = shortcuts.check_id(body.get("id"))
                await self.dev.ensure_saved_map()
                result = await self.dev.send("action", shortcuts.start_params(self.dev.did, sid), timeout=20)
                events.add("shortcut_start", id=sid, result=result)
            elif action == "save":
                wet, modes = self._sc_wetness(), self._sc_modes()
                tasks = shortcuts.rooms_from_ui(body.get("rooms"), mode_values=modes, wetness=wet)
                name = shortcuts.clean_name(body.get("name"))
                map_id = self.dev.saved_map_id()
                if body.get("id") in (None, ""):
                    current = await self._sc_read()
                    sid = shortcuts.next_id(i["id"] for i in current)
                    params = shortcuts.edit_create(sid, name, tasks, map_id)
                    result = await self._sc_call("EDIT_COMMAND", params)
                else:
                    sid = shortcuts.check_id(body.get("id"))
                    current = await self._sc_read()
                    old = next((i for i in current if i["id"] == sid), None)
                    if old is None:
                        raise ValueError("Raumliste nicht mehr auf dem Roboter")
                    if not old.get("editable"):
                        raise ValueError("Dieser Kurzbefehl enthält Zonen oder mehrere Durchgänge und wird nicht überschrieben")
                    result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_tasks(sid, tasks, map_id))
                    if shortcuts.result_ok(result) and old["name"] != name:
                        result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_rename(sid, name))
                events.add("shortcut_save", id=sid, result=result)
            elif action == "rename":
                sid = shortcuts.check_id(body.get("id"))
                result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_rename(sid, body.get("name")))
                events.add("shortcut_rename", id=sid, result=result)
            elif action == "delete":
                sid = shortcuts.check_id(body.get("id"))
                result = await self._sc_call("EDIT_COMMAND", shortcuts.edit_delete(sid))
                events.add("shortcut_delete", id=sid, result=result)
            else:
                raise ValueError("unbekannte Aktion")
            if action == "start":
                if isinstance(result, dict) and result.get("code") not in (0, None):
                    return web.json_response({"ok": False, "error": f"Roboter hat den Start abgelehnt (Code {result.get('code')})", "result": result})
            elif not shortcuts.result_ok(result):
                return web.json_response({"ok": False, "error": "Roboter hat die Änderung nicht bestätigt", "result": result})
            return web.json_response({"ok": True, "result": result})
        except Exception as exc:
            log.warning("Raumlisten-Aktion %s fehlgeschlagen: %s", action, exc)
            return web.json_response({"ok": False, "error": str(exc)})

    async def backups_data(self, request: web.Request) -> web.Response:
        items = await asyncio.to_thread(backups.list_backups, self.data_dir, self.dev.did)
        return web.json_response(items)

    async def backup_image(self, request: web.Request) -> web.Response:
        q = request.query
        body = await asyncio.to_thread(
            backups.read_image, self.data_dir, self.dev.did,
            q.get("slot", ""), q.get("file", ""), q.get("member", ""),
        )
        if body is None:
            raise web.HTTPNotFound()
        return web.Response(body=body, content_type="image/png")

    async def map_png(self, request: web.Request) -> web.Response:
        view = await asyncio.to_thread(self._resolve_view, request.query.get("view"))
        m = await asyncio.to_thread(self._load_map, view)
        if not m:
            raise web.HTTPNotFound()
        show_hidden = request.query.get("hidden") == "1"
        body = await asyncio.to_thread(self._map_png, m, show_hidden)
        return web.Response(body=body, content_type="image/png")

    async def error_image(self, request: web.Request) -> web.Response:
        code = int(request.match_info["code"])
        if code not in ERROR_IMAGES:
            raise web.HTTPNotFound()
        body = await asyncio.to_thread((ERROR_IMAGE_DIR / f"{code}.png").read_bytes)
        return web.Response(body=body, content_type="image/png",
                            headers={"Cache-Control": "public, max-age=86400"})

    async def room_action(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = str(body.get("action") or "")
        if action == "set_cleanset":
            # Nacheinander: jede Nutzlast baut auf den bestaetigten Werten der vorigen auf.
            async with self._cleanset_lock:
                return await self._room_action(body, action)
        return await self._room_action(body, action)

    async def _room_action(self, body: dict[str, Any], action: str) -> web.Response:
        try:
            if action == "request_map":
                frame = str(body.get("frame") or '{"frame_type":"I"}')
                result = await self.dev.raw_action(6, 1, [{"piid": 2, "value": frame}])
                events.add("map_request", result=result)
                return web.json_response({"ok": True, "result": result})
            if action == "clear_path":
                # Nur lokal: verwirft die gesammelte Fahrspur der Cloud, sendet nichts an den Roboter.
                self.dev.clear_map_path()
                return web.json_response({"ok": True, "sent": False})
            if action == "fast_map":
                # START_CUSTOM mit Status 21 = Schnellkartierung
                result = await self.dev.raw_action(4, 1, [{"piid": 1, "value": 21}])
                events.add("fast_map", result=result)
                return web.json_response({"ok": True, "result": result})

            m = self._load_map()
            if not m:
                return web.json_response({"ok": False, "error": "keine Karte geladen"})
            map_id = int(body.get("map_id") or m["map_id"])

            if action == "clean":
                ids = [int(v) for v in (body.get("ids") or [])]
                if not ids:
                    raise ValueError("keine Räume ausgewählt")
                fan_value = self.dev.get("SUCTION_LEVEL")
                fan = int(fan_value if fan_value is not None else 2)
                water = int(self.dev.get("WATER_VOLUME") or 2)
                picked = body.get("times") if isinstance(body.get("times"), dict) else {}
                per_room = body.get("params") if isinstance(body.get("params"), dict) else {}
                cleanlist = []
                for rid in ids:
                    room_fan, room_water = fan, water
                    want = per_room.get(str(rid)) if isinstance(per_room.get(str(rid)), dict) else {}
                    # Saugstufe 0..3 und Feuchtigkeit 1..3 je Raum (Felder 3 und 4 der selects-Liste)
                    if want.get("suction") in shortcuts.SUCTION_LEVELS:
                        room_fan = shortcuts.SUCTION_LEVELS.index(want["suction"])
                    elif isinstance(want.get("suction"), int) and 0 <= want["suction"] <= 3:
                        room_fan = want["suction"]
                    if want.get("water") in shortcuts.WATER_LEVELS:
                        room_water = shortcuts.WATER_LEVELS.index(want["water"]) + 1
                    elif isinstance(want.get("wetness"), int) and 1 <= want["wetness"] <= 32:
                        room_water = {"low": 1, "medium": 2, "high": 3}[wetness_name(want["wetness"])]
                    cleanlist.append([rid, min(3, max(1, int(picked.get(str(rid)) or 1))), room_fan, room_water, 1])
                payload = {"selects": cleanlist}
                params = {
                    "did": self.dev.did,
                    "siid": 4,
                    "aiid": 1,
                    "in": [
                        {"piid": 1, "value": 18},  # SEGMENT_CLEANING
                        {"piid": 10, "value": json.dumps(payload, separators=(",", ":"))},
                    ],
                }
                log.info("Raumreinigung %s", payload)
                await self.dev.ensure_saved_map()
                result = await self.dev.send("action", params, timeout=20)
                events.add("room_clean", ids=ids, payload=events.payload(payload), result=result)
                if isinstance(result, dict) and result.get("code") not in (0, None):
                    return web.json_response({"ok": False, "error": str(result), "result": result})
                return web.json_response({"ok": True, "result": result})

            if action == "zone_clean":
                areas = []
                for area in (body.get("areas") or []):
                    coords = [int(round(float(v))) for v in area[:4]]
                    if len(coords) == 4:
                        areas.append(coords)
                if not areas:
                    raise ValueError("keine Reinigungszone ausgewählt")
                payload = {"areas": areas}
                params = {
                    "did": self.dev.did,
                    "siid": 4,
                    "aiid": 1,
                    "in": [
                        {"piid": 1, "value": 19},  # ZONE_CLEANING
                        {"piid": 10, "value": json.dumps(payload, separators=(",", ":"))},
                    ],
                }
                log.info("Zonenreinigung %s", payload)
                await self.dev.ensure_saved_map()
                result = await self.dev.send("action", params, timeout=20)
                events.add("zone_clean", areas=areas, payload=events.payload(payload), result=result)
                if isinstance(result, dict) and result.get("code") not in (0, None):
                    return web.json_response({"ok": False, "error": str(result), "result": result})
                return web.json_response({"ok": True, "result": result})

            if action == "backup_map":
                result = await self.dev.raw_action(6, 3, [{"piid": 4, "value": str(map_id)}])
                events.add("map_backup", map_id=map_id, result=result)
                return web.json_response({"ok": True, "result": result})

            if action == "rename":
                rid = int(body.get("id"))
                name = str(body.get("name") or "").strip()
                if not name:
                    raise ValueError("leerer Raumname")
                payload = {
                    "nsr": {str(rid): {
                        "name": base64.b64encode(name.encode("utf-8")).decode("ascii"),
                        "type": 0,
                        "index": 0,
                    }},
                    "mapid": map_id,
                }
            elif action == "hide_room":
                # delsr ersetzt auf dem Roboter die bisherige Liste: immer die ganze Liste senden.
                rid = int(body.get("id"))
                hide = bool(body.get("hidden"))
                current = mapactions.hidden_rooms(m.get("info"))
                payload = mapactions.build_map_payload(
                    "hide_rooms", ids=mapactions.update_hidden(current, rid, hide))
            elif action in ("select_map", "rename_map", "rotate_map"):
                # Karten-Edits auf der gewaehlten Karte; Kartenname/Winkel werden geprueft.
                payload = mapactions.build_map_payload(
                    action, map_id=map_id, name=body.get("name"), angle=body.get("angle"))
            elif action == "set_room_type":
                rid = int(body.get("id"))
                seg = (m.get("info") or {}).get("seg_inf")
                entry = seg.get(str(rid)) if isinstance(seg, dict) else None
                entry = entry if isinstance(entry, dict) else {}
                payload = mapactions.build_map_payload(
                    "set_room_type", id=rid, type=body.get("type"), index=entry.get("index"),
                    name=entry.get("name"), map_id=map_id)
            elif action == "set_floor":
                seg = (m.get("info") or {}).get("seg_inf")
                entry = seg.get(str(body.get("id"))) if isinstance(seg, dict) else None
                payload = mapactions.build_map_payload(
                    "set_floor", id=body.get("id"), material=body.get("material"),
                    direction=body.get("direction"), map_id=map_id,
                    old_material=(entry or {}).get("material") if isinstance(entry, dict) else None)
            elif action == "set_order":
                payload = mapactions.build_order(m.get("info"), body.get("ids"))
            elif action == "set_cleanset":
                # Raumwerte der Individuellen Reinigung (Tasshack set_cleanset: {"customeClean": [...]}).
                if self.dev.snapshot().get("ha_state") in ("cleaning", "returning"):
                    raise ValueError("Raumwerte lassen sich nicht während einer Reinigung ändern")
                rooms = body.get("rooms") if isinstance(body.get("rooms"), dict) else {}
                payload = mapactions.build_cleanset(self._cleanset(), rooms)
            elif action == "save_map":
                # hsm speichert die aktuell geladene Karte, nicht eine frei gewaehlte.
                # Optional ``map_id`` im Body (z. B. ID der neuen, noch ungespeicherten
                # Karte aus dem map_frame-Ereignis); Standard: ID der gespeicherten Karte.
                payload = mapactions.build_map_payload("save_map", map_id=map_id)
            elif action == "merge":
                ids = [int(v) for v in (body.get("ids") or [])]
                if len(ids) != 2:
                    raise ValueError("genau zwei Räume auswählen")
                payload = {"msr": ids, "mapid": map_id}
            elif action == "split":
                rid = int(body.get("id"))
                line = [int(round(float(v))) for v in (body.get("line") or [])]
                if len(line) != 4:
                    raise ValueError("Teilungslinie fehlt")
                payload = {"dsrid": line + [rid], "mapid": map_id}
            elif action == "zones":
                walls = [[int(round(float(v))) for v in wall[:4]] for wall in (body.get("walls") or [])]
                zones = [[int(round(float(v))) for v in zone[:4]] for zone in (body.get("zones") or [])]
                no_mops = [[int(round(float(v))) for v in zone[:4]] for zone in (body.get("no_mops") or [])]
                vw = {"line": walls, "rect": zones, "mop": no_mops}
                extras = body.get("extras") or {}
                if isinstance(extras, dict):
                    for key in ("nocpt", "addcpt"):
                        if isinstance(extras.get(key), list):
                            vw[key] = extras[key]
                payload = {"vw": vw}
            else:
                raise ValueError("unbekannte Aktion")
            params = {
                "did": self.dev.did,
                "siid": 6,
                "aiid": 2,
                "in": [{"piid": 4, "value": json.dumps(payload, separators=(",", ":"))}],
            }
            if body.get("dry_run"):
                # Vorschau: Nutzlast zeigen, nichts an den Roboter senden.
                return web.json_response({"ok": True, "dry_run": True, "sent": False, "params": params})
            log.info("Raum-Aktion %s: %s", action, payload)
            result = await self.dev.send("action", params, timeout=20)
            events.add("room_edit", action=action, map_id=map_id, payload=events.payload(payload), result=result)
            if isinstance(result, dict) and result.get("code") not in (0, None):
                return web.json_response({"ok": False, "error": str(result), "result": result})
            rejected = mapactions.rejection_message(result)
            if rejected:
                return web.json_response({"ok": False, "error": rejected, "result": result})
            if action == "rename":
                self._save_room_name(rid, name)
            elif action == "set_cleanset":
                self._cleanset_edits.remember(self._cleanset_key(), rooms)
            return web.json_response({"ok": True, "result": result})
        except Exception as exc:
            log.warning("Raum-Aktion fehlgeschlagen: %s", exc)
            return web.json_response({"ok": False, "error": str(exc)})

    async def command(self, request: web.Request) -> web.Response:
        body: dict[str, Any] = await request.json()
        try:
            if "action" in body:
                action = str(body["action"])
                res = await self.dev.action("charge" if action == "return_to_base" else action)
            elif "method" in body:
                res = await self.dev.send(str(body["method"]), body.get("params"))
            elif "set" in body:
                prop = str(body["set"])
                value = body.get("value")
                res = await self.dev.set_named(prop, value)
            elif "get" in body:
                res = await self.dev.get_properties(list(body["get"]))
            else:
                return web.json_response({"ok": False, "error": "action|method|set|get fehlt"}, status=400)
            results = res if isinstance(res, list) else [res]
            failures = [r.get("code") for r in results if isinstance(r, dict) and r.get("code") not in (0, None)]
            if failures:
                return web.json_response({"ok": False, "error": f"Roboter hat den Befehl abgelehnt (Code {failures[0]})", "result": res})
            return web.json_response({"ok": True, "result": res})
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=500)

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
