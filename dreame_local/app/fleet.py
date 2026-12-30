"""Alle Roboter an diesem Server, unterschieden nach Geraete-ID (did)."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Callable, Iterator

from device import Device

log = logging.getLogger("fleet")

STATE_DIR = "devices"  # /data/devices/<did>/: Zustand aller Roboter ausser dem ersten
MAX_ROBOTS = 16  # ein fehlerhafter Client soll nicht beliebig viele Eintraege anlegen
# Die ID stammt aus der MQTT-Kennung und wird Teil von Dateipfaden und Topics.
_DID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def valid_did(did: str) -> bool:
    return bool(_DID.fullmatch(did)) and did != "unknown"


def saved_dids(data_dir: Path) -> list[str]:
    """Bekannte weitere Roboter aus frueheren Laeufen."""
    return sorted(p.parent.name for p in (data_dir / STATE_DIR).glob("*/device.json") if valid_did(p.parent.name))


class Fleet:
    """``default`` gilt, wo ein Aufruf keinen Roboter nennt; er wechselt im Betrieb nie.

    Kennt der Server noch gar keine ID, uebernimmt der erste Roboter, der sich verbindet, diesen Platz.
    """

    def __init__(self, default: Device, create: Callable[[str], Device] | None = None) -> None:
        self.default = default
        self._devices = [default]
        self._create = create

    @classmethod
    def of(cls, robots: Device | Fleet) -> Fleet:
        return robots if isinstance(robots, cls) else cls(robots)

    def __iter__(self) -> Iterator[Device]:
        return iter(tuple(self._devices))

    def __len__(self) -> int:
        return len(self._devices)

    def add(self, device: Device) -> None:
        self._devices.append(device)

    def get(self, did: str) -> Device | None:
        return next((d for d in self._devices if d.did == str(did)), None)

    def by_topic(self, topic: str) -> Device | None:
        """Roboter zu ``/<art>/<did>/...``; None bei fremder ID, damit sich Zustaende nie mischen."""
        parts = topic.split("/")
        did = parts[2] if len(parts) > 2 and not parts[0] else ""
        found = self.get(did)
        if found is None and self.default.did in ("", "unknown") and valid_did(did):
            return self.default
        return found

    def connect(self, did: str) -> Device | None:
        """Roboter zur ID eines neuen ``device_<did>``; ein unbekannter wird angelegt."""
        found = self.get(did) if valid_did(did) else None
        if found is not None or not valid_did(did):
            return found
        if self.default.did in ("", "unknown"):
            self.default.did = did
            return self.default
        if self._create is None or len(self) >= MAX_ROBOTS:
            log.warning("Roboter %s nicht aufgenommen (höchstens %d)", did, MAX_ROBOTS)
            return None
        device = self._create(did)
        self.add(device)
        log.info("Weiterer Roboter: did=%s", did)
        return device
