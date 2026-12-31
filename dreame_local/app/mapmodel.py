"""Kartendaten fuer die Oberflaeche: gespeicherte und Live-Karte, Raeume, Zonen, Hindernisse, Bild.

Liest nur Dateien und Geraetezustand, kennt kein HTTP. Die Methoden blockieren (Dateien, Bildaufbau)
und gehoeren deshalb aus der Ereignisschleife in ``asyncio.to_thread``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import zlib

from cleanset import CleansetEdits
from device import Device, list_archive, upload_root
from fsutil import write_atomic
import mapactions
import mapblob
from mapstore import MapStore
from mapview import (floor_kinds, from_frame_map, map_markers, path_fit, path_points, path_shift, render_png, robot_marker,
                     room_bboxes)
import obstacles
from problem import Problem, failure
import roomattrs

NO_MAP = failure(Problem("no_map", "keine Kartendaten gefunden"))


class MapModel:
    def __init__(self, device: Device, data_dir: Path, state_dir: Path | None = None) -> None:
        self.dev = device
        self.data_dir = data_dir  # uploads/ und map_archive/, nach did getrennt
        self.state_dir = state_dir or data_dir  # Dateien nur dieses Roboters
        self.store = getattr(device, "maps", None) or MapStore(
            lambda: upload_root(self.data_dir, device.uid, device.did))
        self.edits = CleansetEdits(self.state_dir)
        # Nur neu berechnen, wenn sich die Dateien aendern. Je Eintrag (Signatur, Wert) in einem
        # Tupel, damit gleichzeitige Anfragen in anderen Threads nie beides gemischt sehen.
        self._saved: tuple = (None, None)
        self._live: tuple = (None, None)
        self._live_prop: tuple = (None, None)
        self._archived: tuple = (None, None)
        self._frame_cache: dict = {}

    def _load_live(self, root):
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
        known, item = self._live
        if sig_t == known:
            return item
        best = None
        for name in ("0", "1"):
            path = root / name
            try:
                if not path.is_file():
                    continue
                decoded = mapblob.decode_map_text(path.read_text(errors="replace"))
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
        self._live = (sig_t, best)
        return best

    def live_summary(self) -> dict:
        """Kurzinfo zur Live-Karte fuer die Kartenauswahl (ohne Kartendaten)."""
        m = self.load("live")
        if not m:
            return {"available": False}
        info = m.get("info") or {}
        try:
            curid = int(info.get("curid")) if info.get("curid") not in (None, "") else None
        except (TypeError, ValueError):
            curid = None
        return {"available": True, "curid": curid, "map_id": m["map_id"],
                "complete": info.get("completeFlag"), "width": m["width"], "height": m["height"]}

    def resolve_view(self, requested: str | None) -> str:
        """``live`` oder ``saved``. ``auto``: Live-Karte nur, wenn die aktuelle Karte nicht in Slot 9 steht."""
        if requested == "saved" or not self.load("live"):
            return "saved"
        if requested == "live":
            return "live"
        return "saved" if self.store.current_is_saved() else "live"

    def load(self, view: str = "saved"):
        root = upload_root(self.data_dir, self.dev.uid, self.dev.did)
        if view == "live":
            return self._load_live(root)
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
        known, item = self._saved
        if sig_t == known and item is not None:
            return item
        item = self._load_saved()
        self._saved = (sig_t, item)
        return item

    def _decode_live(self, text: str):
        """Live-Frame decodieren; der letzte Frame wird zwischengespeichert."""
        known, decoded = self._live_prop
        if text != known:
            decoded = mapblob.decode_map_text(text)
            self._live_prop = (text, decoded)
        return decoded

    def _load_saved(self):
        best = None
        active = self.store.active()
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
                decoded = mapblob.decode_map_text(live)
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
            data = json.loads((self.state_dir / "room_names.json").read_text())
            return {str(k): str(v) for k, v in data.items()}
        except Exception:
            return {}

    def save_room_name(self, room_id: int, name: str) -> None:
        names = self._room_names()
        names[str(room_id)] = name
        try:
            write_atomic(self.state_dir / "room_names.json", json.dumps(names, ensure_ascii=False))
        except OSError:
            pass

    def marker_info(self, info, map_id=None):
        """(Kartenlisten-JSON, Quelle der Hindernisse); fehlt ``ai_obstacle``, wird es aus einem Frame ergaenzt.

        Annahme: Tasshack liest ``ai_obstacle`` aus dem Frame-JSON (Live-Karte). Reihenfolge:
        Frame Slot 0/1, Live-Frame (Property 6.1), dann archivierte Frames (Slot 0/1, die
        neuesten ``ARCHIVE_SCAN``). Es zaehlt der erste Frame mit nicht leerer Liste; ist die
        Karten-ID bekannt, muss sie mit der des Frames uebereinstimmen.
        """
        if info.get("ai_obstacle"):
            return info, "map"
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
                obstacles.save(self.state_dir, map_id, found)
            except Exception:
                pass
        else:
            saved = obstacles.load(self.state_dir, map_id)
            if saved:
                found, source = saved["ai_obstacle"], f"saved@{saved.get('saved_at')}"
        return ({**info, "ai_obstacle": found} if found else info), source

    ARCHIVE_SCAN = 20

    def _archived_obstacles(self, map_id):
        """Neueste archivierte Frame-Liste mit Hindernissen: (Liste, Quelle) oder (None, None)."""
        did = self.dev.did
        sig = []
        for slot in self.ALL_SLOTS:
            files = list_archive(self.data_dir, did, slot)[-self.ARCHIVE_SCAN:]
            sig.append((slot, tuple(f.name for f in files)))
        sig = (map_id, tuple(sig))
        known, value = self._archived
        if known == sig:
            return value
        best = (None, None, "")
        for slot, names in sig[1]:
            folder = self.data_dir / "map_archive" / str(did) / slot
            for name in reversed(names):
                try:
                    dec = mapblob.decode_map_text((folder / name).read_text(errors="replace"))
                except Exception:
                    dec = None
                if not dec or not dec[3].get("ai_obstacle"):
                    continue
                if map_id is not None and int.from_bytes(dec[0][0:2], "little") != map_id:
                    continue
                if name > best[2]:
                    best = (dec[3]["ai_obstacle"], f"archive_{slot}/{name}", name)
                break
        self._archived = (sig, (best[0], best[1]))
        return best[0], best[1]

    ALL_SLOTS = tuple(str(i) for i in range(10)) + ("9.frame",)

    def _frames(self, slots=("0", "1")):
        """[(Slot, JSON-Teil)] der Frames in den Slots, neuester zuerst; fehlende Slots entfallen."""
        root = upload_root(self.data_dir, self.dev.uid, self.dev.did)
        cache = self._frame_cache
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
                    decoded = mapblob.decode_map_text((root / name).read_text(errors="replace"))
                    if decoded and isinstance(decoded[3], dict):
                        value = decoded[3]
                except Exception:
                    value = {}
                hit = cache[name] = (key, value)
            found.append((st.st_mtime_ns, name, hit[1]))
        found.sort(key=lambda x: x[0], reverse=True)
        return [(n, v) for _t, n, v in found]

    @staticmethod
    def _shape(value):
        """Nur Typen und Laengen, keine Werte (fuer die Diagnose)."""
        if isinstance(value, list):
            first = value[0] if value else None
            if isinstance(first, list):
                first = {"type": "list", "len": len(first), "types": [type(v).__name__ for v in first][:12]}
            else:
                first = MapModel._shape(first) if value else None
            return {"type": "list", "len": len(value), "first": first}
        if isinstance(value, dict):
            return {"type": "dict", "len": len(value), "keys": sorted(map(str, value))[:12]}
        return {"type": type(value).__name__}

    def cleanset(self):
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
        return self.edits.merge(info.get("cleanset"), self.cleanset_key(), stamp)

    def cleanset_key(self) -> str:
        """Raum-IDs gelten nur innerhalb einer Karte (auch einer noch ungespeicherten: ``curr_id``)."""
        active = self.store.active()
        return f"{self.dev.did}/{self.store.listing()[1] or (active.map_id if active else 0)}"

    def room_list(self, m):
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
            attrs = roomattrs.room_attributes(m.get("info") or {}, self.cleanset())
        except Exception:
            attrs = {}
        hidden = set(mapactions.hidden_rooms(m.get("info")))
        rooms = []
        for rid, b in sorted(bboxes.items()):
            name = names.get(str(rid)) or (attrs.get(rid) or {}).get("name")
            # Rohbild ist von unten nach oben gespeichert; die Integration
            # rendert mit y = height - 1 - raw_y. Fuer die Anzeige und die
            # Klickkoordinaten muessen wir genauso spiegeln.
            display_bbox = [b[0], height - 1 - b[3], b[2], height - 1 - b[1]]
            rooms.append({
                "id": rid,
                "attrs": attrs.get(rid) or {},
                "hidden": rid in hidden,
                "nei": mapactions.neighbor_ids(m.get("info"), rid),
                "name": name or f"Raum {rid}",
                "named": bool(name),  # sonst benennt die Oberflaeche den Raum in ihrer Sprache
                "color": palette[(rid - 1) % len(palette)],
                "bbox": display_bbox,
                "center": [(display_bbox[0] + display_bbox[2]) / 2, (display_bbox[1] + display_bbox[3]) / 2],
                "map_bbox": [
                    origin_x + b[0] * grid, origin_y + b[1] * grid,
                    origin_x + b[2] * grid, origin_y + b[3] * grid,
                ],
            })
        return rooms

    def png(self, view: str | None, show_hidden: bool = False) -> bytes | None:
        m = self.load(self.resolve_view(view))
        return self._render(m, show_hidden) if m else None

    def _render(self, m, show_hidden: bool) -> bytes:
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

    def saved_maps(self) -> dict:
        entries, curr = self.store.listing()
        items = mapactions.map_infos(entries)
        return {"ids": [i["id"] for i in items], "current": curr, "items": items}

    def _robot_and_path(self, m):
        """Roboterposition (Kopf des letzten Live-Frames) und gefahrene Spur in Bildpixeln."""
        origin, grid, height = m["origin"], m["grid"] or 50, m["height"]
        live = self.dev.props.get("6.1")
        robot = robot_marker(mapblob.frame_robot(live) if isinstance(live, str) else None, origin, grid, height)
        raw_path = getattr(self.dev, "map_path_full", "") or getattr(self.dev, "map_path", "")
        path = path_points(raw_path, origin, grid, height, rotated=bool(m.get("live"))) if isinstance(raw_path, str) else []
        return robot, path

    def robot_view(self, view: str | None) -> dict[str, Any]:
        """Leichtgewichtig fuer schnelles Nachfuehren der Roboterposition waehrend der Reinigung."""
        m = self.load(self.resolve_view(view))
        if not m:
            return NO_MAP
        robot, path = self._robot_and_path(m)
        return {"ok": True, "map_id": m["map_id"], "robot": robot, "path": path}

    def path_fit_view(self, view: str | None) -> dict[str, Any]:
        """Diagnose: Trefferquote der gesammelten Fahrspur auf der Karte je Ausrichtung (nur lesend)."""
        view = "saved" if view == "saved" else "live"
        m = self.load(view)
        if not m:
            return NO_MAP
        w, h = m["width"], m["height"]
        pixels = m["raw"][27:27 + w * h]
        fit = path_fit(getattr(self.dev, "map_path_full", "") or self.dev.map_path, pixels, w, h, m["origin"], m["grid"])
        shift = path_shift(self._robot_and_path(m)[1], pixels, w, h)
        return {"ok": True, "view": view, **{k: m[k] for k in ("map_id", "width", "height", "origin", "grid")}, "shift": shift, "fit": fit}

    def room_names_view(self) -> list[dict[str, Any]]:
        m = self.load()
        return [{k: r[k] for k in ("id", "name", "named", "color", "hidden")} for r in self.room_list(m)] if m else []

    def rooms_view(self, view: str | None) -> dict[str, Any]:
        """Alles fuer die Seite „Karte & Raeume“."""
        view = self.resolve_view(view)
        m = self.load(view)
        if not m:
            return NO_MAP
        robot, path = self._robot_and_path(m)
        info, saved = m["info"], self.saved_maps()
        entries = [] if m.get("live") else [x for x in saved["items"] if x["id"] == m["map_id"]]
        marker_info, obstacle_source = self.marker_info(info, m.get("map_id"))
        frames = self._frames()
        all_frames = self._frames(self.ALL_SLOTS)
        return {
            "ok": True,
            "map_id": m["map_id"],
            "width": m["width"],
            "height": m["height"],
            "origin": m["origin"],
            "grid": m["grid"],
            "view": view,
            "live": self.live_summary(),
            "map_angle": next((x["angle"] for x in entries), None),
            "map_name": next((x["name"] for x in entries if x["name"]), ""),
            "source": m["name"],
            "mtime": int(m["mtime"]),
            "rooms": self.room_list(m),
            "room_types": {str(k): v for k, v in roomattrs.SEGMENT_TYPES.items()},
            "maps": saved,
            "zones": info.get("vw") or {},
            "robot": robot,
            "markers": map_markers(m["raw"], marker_info, m["origin"], m["grid"], m["height"]),
            "path": path,
            # Nur Schluesselnamen (keine Werte): zeigt, in welchem Teil welche Kartenfelder liegen.
            "json_keys": {"map": sorted(info), "frame": sorted(frames[0][1] if frames else {})},
            "obstacle_source": obstacle_source,
            "frame_shapes": {slot: {k: self._shape(v) for k, v in fr.items() if isinstance(v, (list, dict))}
                             for slot, fr in frames},
            # Slots (Datei im Upload-Ordner), in denen ``ai_obstacle`` vorkommt: nur Form.
            "obstacle_shape": {
                "map": self._shape(info.get("ai_obstacle")),
                **{f"slot_{slot}": self._shape(fr.get("ai_obstacle"))
                   for slot, fr in all_frames if "ai_obstacle" in fr},
            },
            "slots_present": [slot for slot, _fr in all_frames],
        }
