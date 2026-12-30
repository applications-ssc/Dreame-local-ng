"""Live-Kartenframes eines Roboters fuer die Tasshack-Integration aufbereiten."""
from __future__ import annotations

import json
import time

import events
from device import Device
from mapblob import MapFrame
from mapview import to_frame_map


def as_current_map(dev: Device, blob: str) -> str:
    """Markiert einen gespeicherten I-Frame als aktuelle Live-Karte.

    Die Integration unterscheidet ``saved_map`` und ``_map_data`` anhand
    der JSON-Flags im I-Frame. Zusaetzlich muessen Map-ID, Frame-ID und
    Roboterposition zum aktuellen P-Frame des Roboters passen, sonst
    werden dessen Positions-Updates verworfen.
    """
    try:
        frame = MapFrame.parse(blob)
        info = frame.info if frame else None
        if frame is None or info is None:
            return blob
        live = MapFrame.parse(dev.props.get("6.1"))
        if live:
            # Map-ID der gespeicherten Karte beibehalten, aber Frame-ID und
            # Position des aktuellen Live-Frames setzen. Der Broker schreibt
            # die folgenden P-Frames ebenfalls auf diese Karte um, sodass
            # frame_id+1 jeweils passt.
            frame.follow(live)
            stamp = (live.info or {}).get("timestamp_ms")
            if stamp:
                info["timestamp_ms"] = stamp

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
        if getattr(dev, "map_path", ""):
            info["tr"] = dev.map_path
        frame.info = info
        return frame.encode()
    except Exception:
        return blob


def live_map_blob(dev: Device) -> str:
    """Vollstaendigen I-Frame aus der gespeicherten Map-List liefern.

    Der Roboter stellt im Docked-Zustand keine Live-Karte bereit. Die
    Integration braucht aber einen I-Frame, damit Kamera und Karten-Card
    verfuegbar werden. Wir nehmen deshalb die gespeicherte Karte
    (siehe ``MapStore.active``), nicht den kleinen P-Frame, und markieren
    sie als wiederhergestellte/aktuelle Karte.
    """
    active = dev.maps.active()
    return as_current_map(dev, active.text) if active else ""


class FrameRelay:
    """Schreibt die Kartenframes in den Statusmeldungen eines Roboters auf die gespeicherte Karte um.

    Die Live-P-Frames des Roboters tragen eine temporaere Map-ID (z. B. 5); die Integration verwirft
    sie dann. Beim Weiterleiten wird nur die Map-ID auf die gespeicherte Karte umgeschrieben, Frame-ID
    und Position bleiben die des Live-Frames.
    """

    def __init__(self, device: Device) -> None:
        self.dev = device
        self._noted: tuple = ()
        self._noted_at = 0.0

    def transform(self, payload: bytes) -> bytes:
        """Payload einer ``/status/``-Nachricht; unveraendert, wenn es nichts umzuschreiben gibt."""
        if not self.dev.maps.current_is_saved():
            # Neue, ungespeicherte Etage: Live-Frames gehoeren zu einer anderen Karte als der
            # gespeicherten. Umschreiben oder Ersetzen wuerde sie mit der alten ueberdecken.
            return payload
        try:
            msg = json.loads(payload)
            data = msg.get("data") or {}
            if data.get("method") != "properties_changed":
                return payload
            # Je Frame neu bestimmen (nur ein stat, solange sich nichts aendert): DID/UID stehen oft
            # erst nach CONNECT fest, und die aktive Karte kann wechseln.
            active = self.dev.maps.active()
            saved_map_id = active.map_id if active else 0
            if not saved_map_id:
                return payload
            changed = False
            for param in data.get("params") or []:
                if param.get("siid") != 6 or param.get("piid") != 1:
                    continue
                live = MapFrame.parse(param.get("value"))
                if live is None:
                    continue
                # Pfadsegment (tr) aus dem Live-Frame sammeln. Der I-Frame
                # (gespeicherte Karte) enthaelt keinen Pfad; ohne diese Sammlung
                # wuerde die Action-Antwort die gefahrene Spur immer wieder leeren.
                self.dev.add_map_path((live.info or {}).get("tr"))
                if live.kind == "I":
                    try:
                        restored = self._restored_i_frame(live)
                    except Exception:
                        restored = ""
                    self._note(live, saved_map_id, "restored" if restored else "id_rewritten")
                    if restored:
                        param["value"] = restored
                        changed = True
                        continue
                else:
                    self._note(live, saved_map_id, "id_rewritten")
                live.map_id = saved_map_id
                param["value"] = live.encode()
                changed = True
            return json.dumps(msg, separators=(",", ":")).encode() if changed else payload
        except Exception:
            return payload

    def _restored_i_frame(self, live: MapFrame) -> str:
        """Roboter-I-Frame durch die aufbereitete gespeicherte Karte ersetzen.

        Ein unveraenderter Live-I-Frame hat weder ris=2 noch fsm=1; die
        Integration baut damit _map_data neu auf und zeigt nur Umriss und
        Teilfaerbung. Frame-ID, Position und Zeitstempel bleiben die des
        eingehenden Frames, damit folgende P-Frames passen.
        """
        blob = live_map_blob(self.dev)
        # Position und Frame-ID stammen schon aus props["6.1"]; hier zaehlt der Frame, der
        # gerade weitergeleitet wird.
        out = MapFrame.parse(blob) if blob else None
        if out is None:
            return ""
        out.follow(live)
        out.raw[4] = live.raw[4]
        stamp, info = (live.info or {}).get("timestamp_ms"), out.info
        if stamp and info is not None:
            info["timestamp_ms"] = stamp
            out.info = info
        return out.encode()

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
