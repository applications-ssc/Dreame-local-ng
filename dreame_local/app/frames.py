"""Live-Kartenframes eines Roboters fuer die Tasshack-Integration aufbereiten."""
from __future__ import annotations

import asyncio
import json
import time
from typing import TYPE_CHECKING, Any

import events
from mapblob import MapFrame
from mapstore import ActiveMap, shows_map
from mapview import to_frame_map

if TYPE_CHECKING:
    from device import Device


class LiveMap:
    """Die gespeicherte Karte eines Roboters als aktueller I-Frame.

    Die Integration unterscheidet ``saved_map`` und ``_map_data`` anhand der JSON-Flags im
    I-Frame. Zusaetzlich muessen Map-ID, Frame-ID und Roboterposition zum aktuellen P-Frame
    passen, sonst werden dessen Positions-Updates verworfen.

    Der unveraenderliche Teil wird je Kartendatei gemerkt, der fertige Blob, solange sich weder
    Karte noch Live-Frame noch Spur aendern. Alle Methoden duerfen in einem Thread laufen.
    """

    def __init__(self) -> None:
        self._base: tuple[str, bytes, dict[str, Any]] | None = None
        self._live: tuple[Any, MapFrame | None, Any] = (None, None, None)
        self._done: tuple[tuple, str] | None = None

    def _prepared(self, text: str) -> tuple[bytes, dict[str, Any]] | None:
        """Frame mit umgestellten Pixeln und Flags, noch ohne Position und Spur."""
        base = self._base
        if base is None or base[0] != text:
            frame = MapFrame.parse(text)
            info = frame.info if frame else None
            if frame is None or info is None:
                return None
            info["rpur"] = 1
            # Die Integration erlaubt Raum-/Kartenaktionen nur bei
            # saved_map_status == 2 (has_saved_map). Der importierte Frame
            # hat keinen ris-Wert und wird sonst als "nicht gespeichert"
            # behandelt ("Diese Aktion ist auf der aktuellen Karte nicht
            # verfügbar").
            info["ris"] = 2
            # Kompatibilitaetsmodus fuer die unveraenderte Tasshack-
            # Integration: Der saved_map_status==2-Zweig verwirft die
            # Segment-IDs. Der frame_map-Zweig (fsm=1) behaelt sie. Dafuer
            # muessen die Rohpixel auf die frame_map-Kodierung umgestellt
            # werden: Raumpixel = segment_id << 2, Wand = 255, Boden = 248,
            # Unbekannt = 244.
            info["fsm"] = 1
            frame.pixels = to_frame_map(frame.pixels)
            base = self._base = (text, bytes(frame.raw[:frame.image_end]), info)
        return base[1], base[2]

    def _parsed_live(self, value: Any) -> tuple[MapFrame | None, Any]:
        """Live-Frame (Property 6.1) und sein Zeitstempel."""
        seen = self._live
        if seen[0] is None or seen[0] != value:
            frame = MapFrame.parse(value)
            seen = self._live = (value, frame, (frame.info or {}).get("timestamp_ms") if frame else None)
        return seen[1], seen[2]

    def blob(self, text: str, live_text: Any, path: str, relayed: MapFrame | None = None) -> str:
        """``text`` als aktuelle Live-Karte; unveraendert, wenn sie sich nicht aufbereiten laesst.

        ``live_text`` ist Property 6.1. ``relayed`` ist ein Frame, den der Broker gerade
        weiterleitet: Dann gelten dessen Position, Frame-ID und Art.
        """
        try:
            prepared = self._prepared(text)
            if prepared is None:
                return text
            live, stamp = self._parsed_live(live_text)
            if relayed:
                live, stamp = relayed, (relayed.info or {}).get("timestamp_ms") or stamp
            head = (bytes(live.raw[2:4]), bytes(live.raw[5:11]), relayed.raw[4] if relayed else None) if live else None
            key = (text, head, stamp, path)
            done = self._done
            if done is not None and done[0] == key:
                return done[1]
            pixels, info = prepared
            frame = MapFrame(pixels)
            if live:
                # Map-ID der gespeicherten Karte beibehalten. Der Broker schreibt die folgenden
                # P-Frames ebenfalls auf diese Karte um, sodass frame_id+1 jeweils passt.
                frame.follow(live)
            if relayed:
                frame.raw[4] = relayed.raw[4]
            info = dict(info)
            if stamp:
                info["timestamp_ms"] = stamp
            if path:
                info["tr"] = path
            frame.info = info
            out = frame.encode()
            self._done = (key, out)
            return out
        except Exception:
            return text


async def live_map_blob(dev: Device) -> str:
    """Vollstaendiger I-Frame fuer die Integration.

    Bevorzugt der neueste Frame, den der Roboter selbst hochgeladen hat: Er enthaelt Raeume,
    Hindernisse und Spur, und die folgenden P-Frames schliessen mit Karten- und Frame-ID an ihn an.
    Fehlt ein brauchbarer (siehe ``MapStore.robot_map``), wird die gespeicherte Karte
    (``MapStore.active``) als aktuelle Karte aufbereitet, damit Kamera und Karten-Card auch
    im Docked-Zustand verfuegbar sind.
    """
    # Zustand im Event-Loop lesen, gerechnet wird im Thread
    live, path = dev.props.get("6.1"), dev.map_path

    def build() -> str:
        active = dev.maps.active()
        if active is None:
            return ""
        frame = MapFrame.parse(live)
        robot = dev.maps.robot_map(active, frame.map_id if frame else None)
        return robot.text if robot else dev.live_map.blob(active.text, live, path)

    return await asyncio.to_thread(build)


def _parse(value: Any) -> tuple[MapFrame | None, dict[str, Any]]:
    frame = MapFrame.parse(value)
    return frame, (frame.info or {}) if frame else {}


class FrameRelay:
    """Reicht die Kartenframes in den Statusmeldungen eines Roboters weiter, wenn noetig umgeschrieben.

    Die Live-Frames tragen eine laufende Map-ID (z. B. 1), nicht die der gespeicherten Karte. Kennt die
    Integration den I-Frame des Roboters mit derselben ID (``MapStore.robot_map``), bleiben sie
    unveraendert: Eine andere ID wuerde sie zwingen, die Karte bei jedem Frame neu anzufordern.
    Sonst hat sie die aufbereitete gespeicherte Karte, und nur die Map-ID wird auf diese
    umgeschrieben. Frame-ID und Position bleiben die des Live-Frames.
    """

    def __init__(self, device: Device) -> None:
        self.dev = device
        self._map_text = ""  # gespeicherte Karte beim letzten Live-Frame
        self._noted: tuple = ()
        self._noted_at = 0.0

    async def transform(self, payload: bytes) -> bytes:
        """Payload einer ``/status/``-Nachricht; unveraendert, wenn es nichts umzuschreiben gibt.

        Die Kartenarbeit laeuft im Thread, der Zustand des Roboters aendert sich nur im Event-Loop.
        Der Broker wartet je Roboter auf das Ergebnis, die Reihenfolge der Nachrichten bleibt also.
        """
        try:
            msg = json.loads(payload)
            data = msg.get("data") or {}
            if data.get("method") != "properties_changed":
                return payload
            maps = [p for p in data.get("params") or [] if p.get("siid") == 6 and p.get("piid") == 1]
            if not maps:
                return payload
            # Je Frame neu bestimmen (nur ein stat, solange sich nichts aendert): DID/UID stehen oft
            # erst nach CONNECT fest, und die aktive Karte kann wechseln.
            active = await asyncio.to_thread(self._saved_map)
            if active is None or not active.map_id:
                return payload
            changed = False
            for param in maps:
                live, info = await asyncio.to_thread(_parse, param.get("value"))
                if live is None:
                    continue
                # Pfadsegment (tr) aus dem Live-Frame sammeln. Der I-Frame
                # (gespeicherte Karte) enthaelt keinen Pfad; ohne diese Sammlung
                # wuerde die Action-Antwort die gefahrene Spur immer wieder leeren.
                self.dev.add_map_path(info.get("tr"), None if info.get("nr") else live.robot)
                if await asyncio.to_thread(self._robot_shown, live, info, active):
                    self._note(live, active.map_id, "passed")
                    continue
                self._note(live, active.map_id, "restored" if live.kind == "I" else "id_rewritten")
                param["value"] = await asyncio.to_thread(
                    self._rewrite, live, active, self.dev.props.get("6.1"), self.dev.map_path)
                changed = True
            return json.dumps(msg, separators=(",", ":")).encode() if changed else payload
        except Exception:
            return payload

    def _saved_map(self) -> ActiveMap | None:
        # Neue, ungespeicherte Etage: Live-Frames gehoeren zu einer anderen Karte als der
        # gespeicherten. Umschreiben oder Ersetzen wuerde sie mit der alten ueberdecken.
        return self.dev.maps.active() if self.dev.maps.current_is_saved() else None

    def _robot_shown(self, live: MapFrame, info: dict[str, Any], active: ActiveMap) -> bool:
        """True, wenn die Integration mit dem unveraenderten Frame arbeiten kann."""
        if live.kind == "I":
            return shows_map(info, active) is not None
        known, self._map_text = self._map_text, active.text
        if known and known != active.text:
            # Gespeicherte Karte geaendert (z. B. Raumname): einmal umschreiben, dann fordert die
            # Integration die Karte neu an und bekommt den neuen Stand.
            return False
        robot = self.dev.maps.robot_map(active, live.map_id)
        return robot is not None and robot.map_id == live.map_id

    def _rewrite(self, live: MapFrame, active: ActiveMap, live_text: Any, path: str) -> str:
        """I-Frame durch die aufbereitete gespeicherte Karte ersetzen, sonst nur die Karten-ID umschreiben.

        Ein unveraenderter Live-I-Frame hat weder ris=2 noch fsm=1; die
        Integration baut damit _map_data neu auf und zeigt nur Umriss und
        Teilfaerbung. Frame-ID, Position und Zeitstempel bleiben die des
        eingehenden Frames, damit folgende P-Frames passen.
        """
        if live.kind == "I":
            return self.dev.live_map.blob(active.text, live_text, path, relayed=live)
        live.map_id = active.map_id
        return live.encode()

    def _note(self, live: MapFrame, saved_map_id: int, action: str) -> None:
        """Diagnose: Karten-ID/Typ/Groesse der Live-Frames und was damit geschah.

        Nur bei Aenderung oder hoechstens alle 30 s, damit der Ereignispuffer
        nicht ueberlaeuft. Hilft zu erkennen, ob der Roboter eine andere
        Karte als die gespeicherte (saved_map_id) meldet.
        """
        now = time.monotonic()
        sig = (live.map_id, live.kind, live.width, live.height, saved_map_id, action)
        if sig == self._noted and now - self._noted_at < 30:
            return
        self._noted, self._noted_at = sig, now
        events.add("map_frame", did=self.dev.did, live_map_id=live.map_id, frame=live.kind, w=live.width, h=live.height,
                   saved_map_id=saved_map_id, action=action)
