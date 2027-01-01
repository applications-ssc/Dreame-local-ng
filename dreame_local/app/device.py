"""Dreame-Geraeteprotokoll (Cloud-Ersatz): Zustand, Queries, Kommandos."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import secrets
import shutil
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import events
from frames import LiveMap
from fsutil import write_atomic
from mapstore import MapStore
from mapview import MOVE, path_strokes, trim_path
from models import ModelProfile, profile
from problem import Problem, RobotOffline, RobotTimeout, invalid

# Laengere Spur nur fuer die Anzeige (``map_path`` selbst bleibt auf PATH_LIMIT begrenzt, weil es an HA geht)
FULL_PATH_LIMIT = 400000  # Zeichen
FULL_PATH_KEEP = 360000
PATH_SAVE_DELAY = 60.0  # s; so viel Spur geht bei einem Stromausfall hoechstens verloren

log = logging.getLogger("device")

MAP = json.loads((Path(__file__).parent / "mapping.json").read_text())
PROPS: dict[str, dict[str, int]] = MAP["properties"]
ACTIONS: dict[str, dict[str, int]] = MAP["actions"]
STATES: dict[str, int] = MAP["state"]
ERRORS: dict[str, int] = MAP["error"]
SUCTION: dict[str, int] = MAP["suction"]
WATER: dict[str, int] = MAP["water"]
MODE: dict[str, int] = MAP["mode"]

# Rueckwaerts-Maps: Wert -> Name
def _rev(d: dict[str, int]) -> dict[int, str]:
    return {v: k for k, v in d.items()}


STATE_NAMES = _rev(STATES)
ERROR_NAMES = _rev(ERRORS)

# Klartexte der MOVA-Home-App (Plugin mova.vacuum.r9540h, DE/EN) je Fehlercode,
# erzeugt mit tools/gen_error_names.py aus der APK-Analyse.
ERROR_TEXTS: dict[str, dict[str, Any]] = json.loads(
    (Path(__file__).parent / "error_names.json").read_text(encoding="utf-8"))


ERROR_IMAGE_DIR = Path(__file__).parent / "error_images"
# Erklaergrafiken der App: resources/image/light/warn_<Code>.png (auf 320 px verkleinert)
ERROR_IMAGES: set[int] = {int(p.stem) for p in ERROR_IMAGE_DIR.glob("*.png") if p.stem.isdigit()}


ERROR_LANGUAGES = ("de", "en")


def error_text(code: Any, lang: str = "de") -> dict[str, Any]:
    """Anzeigetexte zu einem Fehlercode: title (App-Name oder Ersatz), desc, known.

    Ohne App-Eintrag wird die technische Bezeichnung als Ersatz genannt, damit
    nichts verschluckt wird (known=False)."""
    if code in (None, 0):
        return {"title": None, "desc": None, "known": False}
    e = ERROR_TEXTS.get(str(code))
    if e and e.get(lang):
        return {"title": e[lang], "desc": e.get(f"desc_{lang}"), "known": True}
    tech = ERROR_NAMES.get(code)
    title = f"Unbekannte Meldung ({tech})" if tech else "Unbekannte Meldung"
    return {"title": title, "desc": None, "known": False}


def known_error_texts(code: Any) -> dict[str, dict[str, Any]]:
    """App-Texte zu einem Fehlercode je Sprache; ohne App-Eintrag leer, den Ersatz formuliert die Oberflaeche."""
    texts = {lang: error_text(code, lang) for lang in ERROR_LANGUAGES}
    return {lang: {"title": t["title"], "desc": t["desc"]} for lang, t in texts.items() if t["known"]}


SUCTION_NAMES = _rev(SUCTION)
WATER_NAMES = _rev(WATER)
MODE_NAMES = _rev(MODE)


# Modelle mit Feuchtigkeitswert (``ModelProfile.wetness``) statt 1..3:
# Tasshack setzt 5 (leicht trocken), 16 (feucht), 27 (nass) und wertet
# <6 = niedrig, 6..26 = mittel, >26 = hoch aus (_wetness_level_changed).
WETNESS_VALUES = {"low": 5, "medium": 16, "high": 27}
WETNESS_MAX = 32


def wetness_name(value: Any) -> str | None:
    """Wassermenge (low/medium/high) aus einem Feuchtigkeitswert (Tasshack-Grenzen)."""
    try:
        v = int(value)
    except (TypeError, ValueError):
        return None
    if v <= 0:
        return None
    if v < 6:
        return "low"
    if v > 26:
        return "high"
    return "medium"


# CleanGenius (Tasshack: DreameVacuumAutoSwitchProperty.CLEANGENIUS = "SmartHost",
# Wert in AUTO_SWITCH_SETTINGS 4.50 als {"k":"SmartHost","v":n}; 0 aus,
# 1 Routine-Reinigung, 2 Gruendliche Reinigung). CLEANGENIUS_MODE (28.5):
# 2 = Saugen und Wischen, 3 = Erst saugen, dann wischen.
CLEANGENIUS_KEY = "SmartHost"
CLEANGENIUS_VALUES = {"off": 0, "routine_cleaning": 1, "deep_cleaning": 2}
CLEANGENIUS_NAMES = {v: k for k, v in CLEANGENIUS_VALUES.items()}
CLEANGENIUS_MODE_VALUES = {"vacuum_and_mop": 2, "mop_after_vacuum": 3}
CLEANGENIUS_MODE_NAMES = {v: k for k, v in CLEANGENIUS_MODE_VALUES.items()}


def parse_auto_switch(value: Any) -> dict[str, Any]:
    """AUTO_SWITCH_SETTINGS (JSON-Text; Liste oder einzelnes {"k","v"}) -> {key: value}."""
    if isinstance(value, (str, bytes)):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    if isinstance(value, dict):
        value = [value]
    out: dict[str, Any] = {}
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict) and "k" in item and "v" in item:
                out[str(item["k"])] = item["v"]
    return out


def upload_candidates(data_dir: Path, uid: str, did: str) -> list[Path]:
    """Moegliche Upload-Verzeichnisse genau dieses Geraets, bevorzugt zuerst.

    * ``ali_dreame/<uid>/<did>``: normales Layout (UID bekannt).
    * ``ali_dreame/<did>``: Layout ohne UID. Entsteht, wenn der Roboter
      Upload-URLs anfordert, bevor die UID bekannt ist (aelterer Stand:
      ``ali_dreame//<did>/<n>``).
    * Bei leerer UID zusaetzlich ein *eindeutiges* ``ali_dreame/*/<did>``.

    Nie ein Verzeichnis eines anderen Kontos oder Geraets waehlen, wenn die
    UID bekannt ist oder mehrere Konten zur DID existieren.
    """
    base = data_dir / "uploads" / "ali_dreame"
    uid, did = str(uid or ""), str(did)
    candidates: list[Path] = []
    if uid:
        candidates.append(base / uid / did)
    else:
        accounts = [p for p in base.glob("*/*") if p.name == did and p.is_dir()]
        if len(accounts) == 1:
            candidates.append(accounts[0])
    candidates.append(base / did)
    return candidates


def _map_stamp(root: Path) -> float:
    """Neueste Aenderungszeit der Kartenlisten-Dateien (9, 9.frame) eines Verzeichnisses."""
    newest = 0.0
    for name in ("9", "9.frame"):
        try:
            newest = max(newest, (root / name).stat().st_mtime)
        except OSError:
            continue
    return newest


def upload_root(data_dir: Path, uid: str, did: str) -> Path:
    """Upload-Verzeichnis eines Geraets (ali_dreame/<uid>/<did>).

    Existieren mehrere Layouts desselben Geraets (mit und ohne UID), gewinnt
    das mit der neuesten Karte; bei Gleichstand die Reihenfolge von
    :func:`upload_candidates`.
    """
    existing = [p for p in upload_candidates(data_dir, uid, did) if p.is_dir()]
    if not existing:
        return data_dir / "uploads" / "ali_dreame" / str(uid or "") / str(did)
    return max(existing, key=_map_stamp)


_TENANT_PREFIX = re.compile(r"^iot/tmp/\d{6}/")


def strip_tenant_prefix(name: str) -> str:
    """Entfernt ``iot/tmp/<Mandant>/`` aus Download-Pfaden.

    Die Dreame-App sendet Mandant 000000, die MOVA-App ``Tenant-Id: 000002``
    (Beleg: APK-Analyse MOVA Home 1.6.9, ``tj3.java``). Dass auch der Pfad
    000002 enthaelt, ist eine Annahme, daher wird jeder sechsstellige Mandant
    toleriert.
    """
    return _TENANT_PREFIX.sub("", name)


def resolve_upload_alias(data_dir: Path, uid: str, did: str, name: str) -> str:
    """Dieselbe Indexdatei in einem anderen Layout desselben Geraets finden.

    ``name`` ist ein angefragter Objektname (``ali_dreame/<uid>/<did>/<n>``,
    ``ali_dreame//<did>/<n>`` oder ``ali_dreame/<did>/<n>``). Liefert den
    Pfad relativ zu ``uploads`` oder ``""``. Fremde Konten werden nicht
    beruecksichtigt.
    """
    parts = [p for p in str(name).split("/") if p]
    if len(parts) < 3 or parts[0] != "ali_dreame" or parts[-2] != str(did):
        return ""
    if len(parts) == 4 and uid and parts[1] != str(uid):
        return ""
    uploads = data_dir / "uploads"
    best: Path | None = None
    for root in upload_candidates(data_dir, uid, did):
        target = root / parts[-1]
        try:
            if target.is_file() and (best is None or target.stat().st_mtime > best.stat().st_mtime):
                best = target
        except OSError:
            continue
    return str(best.relative_to(uploads)) if best else ""


ARCHIVE_DIR = "map_archive"
DEFAULT_ARCHIVE_KEEP = 20
_SLOT_RE = re.compile(r"^\d+(\.frame)?$")


def archive_target(name: str) -> tuple[str, str] | None:
    """(did, slot) aus einem Upload-Objektnamen; None, wenn kein Kartenslot."""
    parts = [p for p in str(name).split("/") if p]
    if len(parts) not in (3, 4) or parts[0] != "ali_dreame":
        return None
    did, slot = parts[-2], parts[-1]
    if not _SLOT_RE.match(slot) or did in ("", ".", ".."):
        return None
    return did, slot


def archive_upload(
    data_dir: Path, name: str, source: Path, keep: int = DEFAULT_ARCHIVE_KEEP,
    now: float | None = None,
) -> Path | None:
    """Hochgeladene Kartendatei zusaetzlich mit Zeitstempel archivieren.

    Der Roboter ueberschreibt Slot 9 (und 8, 9.frame, ...) bei jedem Upload.
    Hier landet eine Kopie unter ``map_archive/<did>/<slot>/<UTC-Zeitstempel>``
    (unabhaengig vom UID-Layout, damit ein Wechsel mit/ohne UID das Archiv
    nicht teilt). Unveraenderter Inhalt wird nicht erneut archiviert; pro Slot
    bleiben die neuesten ``keep`` Eintraege (``keep <= 0`` schaltet das
    Archiv ab). Liefert den Archivpfad oder None.
    """
    target = archive_target(name)
    if target is None or keep <= 0:
        return None
    did, slot = target
    folder = data_dir / ARCHIVE_DIR / did / slot
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    existing = sorted(folder.glob("*.bin")) if folder.is_dir() else []
    if existing:
        try:
            if existing[-1].with_suffix(".sha256").read_text().strip() == digest:
                return None
        except OSError:
            pass
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() if now is None else now))
    # Laufnummer hinter dem Zeitstempel: lexikalische Sortierung = zeitliche.
    n = 0
    dest = folder / f"{stamp}_{n:02d}.bin"
    while dest.exists():
        n += 1
        dest = folder / f"{stamp}_{n:02d}.bin"
    folder.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(".part")
    shutil.copy2(source, part)
    part.replace(dest)
    dest.with_suffix(".sha256").write_text(digest)
    for old in sorted(folder.glob("*.bin"))[:-keep]:
        for f in (old, old.with_suffix(".sha256")):
            try:
                f.unlink()
            except OSError:
                pass
    return dest


def list_archive(data_dir: Path, did: str, slot: str = "9") -> list[Path]:
    """Archivierte Staende eines Slots, aelteste zuerst."""
    folder = data_dir / ARCHIVE_DIR / str(did) / str(slot)
    return sorted(folder.glob("*.bin")) if folder.is_dir() else []


IDENTITY_FILE = "device.json"


def load_identity(data_dir: Path) -> dict[str, str]:
    """Zuletzt gelernte Geraete-Identitaet (did/uid/model/region/ver) aus /data."""
    try:
        data = json.loads((data_dir / IDENTITY_FILE).read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: str(data[k]) for k in ("did", "uid", "model", "region", "ver") if data.get(k)}


HA_STATE = {
    "SWEEPING": "cleaning",
    "MOPPING": "cleaning",
    "SWEEPING_AND_MOPPING": "cleaning",
    "SECOND_CLEANING": "cleaning",
    "SPOT_CLEANING": "cleaning",
    "INITIAL_DEEP_CLEANING": "cleaning",
    "EXTRA_CLEANING": "cleaning",
    "FLOOR_MAINTAINING": "cleaning",
    "SANITIZING": "cleaning",
    "IDLE": "idle",
    "WAITING_FOR_TASK": "idle",
    "BUILDING": "idle",
    "PAUSED": "paused",
    "WASHING_PAUSED": "paused",
    "MONITORING_PAUSED": "paused",
    "ERROR": "error",
    "RETURNING": "returning",
    "RETURNING_TO_WASH": "returning",
    "RETURNING_INSTALL_MOP": "returning",
    "RETURNING_REMOVE_MOP": "returning",
    "RETURNING_AUTO_EMPTY": "returning",
    "RETURNING_TO_DRAIN": "returning",
    "CHARGING": "docked",
    "CHARGING_COMPLETED": "docked",
    "SMART_CHARGING": "docked",
    "ENTERING_DOCK": "returning",
    "LEAVING_DOCK": "cleaning",
    "UPGRADING": "idle",
}


POLL_PROPS = [
    "STATE", "ERROR", "BATTERY_LEVEL", "CHARGING_STATUS", "STATUS", "TASK_STATUS",
    "CLEANING_TIME", "CLEANED_AREA", "CLEANING_PROGRESS", "CLEANING_MODE", "CLEANING_PAUSED",
    "SUCTION_LEVEL", "WATER_VOLUME", "WETNESS_LEVEL", "WATER_TANK", "DRYING_PROGRESS",
    "MAIN_BRUSH_LEFT", "MAIN_BRUSH_TIME_LEFT", "SIDE_BRUSH_LEFT", "SIDE_BRUSH_TIME_LEFT",
    "FILTER_LEFT", "FILTER_TIME_LEFT", "SENSOR_DIRTY_LEFT", "SENSOR_DIRTY_TIME_LEFT",
    "TOTAL_CLEANED_AREA", "TOTAL_CLEANING_TIME", "CLEANING_COUNT",
    "AUTO_SWITCH_SETTINGS", "CLEANGENIUS_MODE", "SELF_CLEAN", "CHILD_LOCK", "CARPET_BOOST", "DND", "MAP_INDEX", "MAP_NAME",
    "CUSTOMIZED_CLEANING", "MOP_IN_STATION", "WATER_CHECK", "LOW_WATER_WARNING", "DRYING_TIME", "SELF_WASH_BASE_STATUS",
]


def _envelope(payload: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    """Nachricht und ihr ``data``-Objekt; leere dicts, wenn die Form nicht passt."""
    try:
        msg = json.loads(payload)
    except ValueError:
        return {}, {}
    if not isinstance(msg, dict):
        return {}, {}
    data = msg.get("data")
    return msg, data if isinstance(data, dict) else {}


TASK_STATUS = "4.7"
TASK_DONE = 0
# Tasshack DreameVacuumTaskStatus: Komplett-, Zonen-, Raum-, Punktreinigung, Schnellkartierung, Rundfahrt
# (Strecke, Punkt). Pausen, Waschen und Rueckwege haben eigene Werte und gehoeren zur laufenden Aufgabe.
TASK_RUNNING = {1, 2, 3, 4, 5, 20, 22}
MOVE_STEP = 100  # mm; kleinere Positionsaenderungen sind kein Fahrweg
MOVE_GAP = 2000  # mm; groessere Spruenge (Meldungen fehlen, Roboter umgesetzt) nicht verbinden. Annahme: Takt 2 bis 3 s


def starts_new_path(params: Any) -> bool:
    """START (siid 2 / aiid 1) oder START_CUSTOM (4 / 1) mit Modus 2 (Clean & Map) bzw. 21 (Schnellkartierung).

    Eine Kartierung beginnt mit einem neuen Koordinatensystem; die alte Spur passt dann nicht
    mehr zur Karte. Gilt fuer jeden Weg zum Roboter: Web-UI, HA-Entitaeten und Tasshack-API.
    """
    if not isinstance(params, dict):
        return False
    target = (str(params.get("siid")), str(params.get("aiid")))
    if target == ("2", "1"):
        return True
    return target == ("4", "1") and any(
        isinstance(i, dict) and str(i.get("piid")) == "1" and str(i.get("value")) in ("2", "21")
        for i in params.get("in") or [])


class Device:
    def __init__(
        self,
        did: str,
        uid: str,
        model: str,
        region: str,
        publish: Callable[[str, str], Awaitable[int]],
        upload_base: str = "",
        data_dir: Path | None = None,
        state_dir: Path | None = None,
    ) -> None:
        self.did = str(did)
        self.uid = uid
        self.model = model
        self.region = region
        self._publish = publish
        self.upload_base = upload_base.rstrip("/")
        self.data_dir = data_dir or Path("/data")  # gemeinsam: uploads/ und map_archive/ sind nach did getrennt
        self.state_dir = state_dir or self.data_dir  # Dateien nur dieses Roboters
        self.name = self.named("Dreame")
        self.auto_switch: dict[str, Any] = {}    # AUTO_SWITCH_SETTINGS: Schluessel -> Wert
        self.props: dict[str, Any] = {}          # "siid.piid" -> value
        self.extra: dict[str, Any] = {}          # props wie ota_state
        self.info: dict[str, Any] = {}
        self.map_info: str | None = None
        self.maps = MapStore(self.upload_root)
        self.live_map = LiveMap()
        self.map_path = ""                       # gesammelte tr-Pfadsegmente (begrenzt, geht als ``tr`` an HA)
        self.map_path_full = ""                  # laengere Spur nur fuer die Web-Anzeige
        try:
            path_file = self.state_dir / "map_path.txt"
            if path_file.is_file():
                self.map_path = path_file.read_text().strip()
            full_file = self.state_dir / "map_path_full.txt"
            if full_file.is_file():
                self.map_path_full = trim_path(full_file.read_text().strip(), FULL_PATH_LIMIT, FULL_PATH_KEEP)
        except OSError:
            pass
        self._path_new = ""                      # Ende von map_path_full, das noch nicht in der Datei steht
        self._path_rewrite = False               # Anfang gekuerzt: Datei ganz neu schreiben
        self._path_timer: asyncio.TimerHandle | None = None
        self._task_done = False                  # letzte Aufgabe beendet: die naechste beginnt eine neue Spur
        self._position: tuple[int, int] | None = None  # letzte gemeldete Position
        self._move: list[tuple[int, int]] = []   # Fahrt seit dem letzten Spurstueck
        if not self.map_path_full:
            self.map_path_full = self.map_path
            self._path_rewrite = True
        self.online = False
        # Firmware-Version aus dem letzten Lauf: Die Integration leitet daraus
        # Faehigkeiten ab (z. B. Fluffing Roller, Roller-Mop-Filter). Ohne sie
        # wuerde die API bis zum naechsten dev_start eine Ersatzversion melden.
        self.ver: str | None = load_identity(self.state_dir).get("ver")
        self._mid = int(time.time()) % 100000
        self._id = 1000
        self._pending: dict[int, asyncio.Future] = {}
        self._poll_task: asyncio.Task | None = None
        self.last_seen = 0.0
        self.listeners: list[Callable[[], Awaitable[None]]] = []
        self.firmware_log: dict[str, Any] = {}

    @property
    def is_first(self) -> bool:
        """Der erste Roboter liegt direkt in ``/data`` und behaelt Namen und MAC aus der Konfiguration."""
        return self.state_dir == self.data_dir

    def named(self, base: str) -> str:
        """Eindeutiger Name: Weitere Roboter tragen ihre ID dahinter."""
        return base if self.is_first else f"{base} {self.did}"

    @property
    def profile(self) -> ModelProfile:
        return profile(self.model)

    # ------------------------------------------------------------------ topics
    @property
    def status_topic(self) -> str:
        return f"/status/{self.did}/{self.uid}/{self.model}/{self.region}/"

    @property
    def query_topic(self) -> str:
        return f"/query/{self.did}/{self.uid}/{self.model}/{self.region}/"

    @property
    def recv_topic(self) -> str:
        return f"/recv/{self.did}/{self.uid}/{self.model}/{self.region}/"

    @property
    def ctrl_topic(self) -> str:
        return f"/ctrl/{self.did}/"

    @property
    def result_topic(self) -> str:
        return f"/result/{self.did}/"

    # ---------------------------------------------------------------- lifecycle
    async def set_online(self, online: bool) -> None:
        self.online = online
        if online:
            self.last_seen = time.time()
        await self._notify()
        if online:
            self._start_poll(delay=4)

    def _start_poll(self, delay: float = 0) -> None:
        """``poll_all`` als eigene Aufgabe; ersetzt eine noch laufende Abfrage.

        Nie direkt aus ``on_message`` abwarten: Die Antworten kommen ueber
        dieselbe Leseschleife, die dann bis zum Zeitlimit stillsteht.
        """
        async def _poll() -> None:
            await asyncio.sleep(delay)
            if self.online:
                await self.poll_all()

        if self._poll_task is not None:
            self._poll_task.cancel()
        # Referenz halten, sonst darf der GC die laufende Aufgabe verwerfen.
        self._poll_task = asyncio.create_task(_poll(), name="poll")

    def save_identity(self) -> None:
        """did/uid/model/region/ver in /data/device.json merken (kein Eintrag in der Compose-Datei noetig)."""
        if self.did in ("", "unknown") or not self.model:  # ohne Modell war es vielleicht kein Roboter
            return
        data = {"did": self.did, "uid": self.uid, "model": self.model, "region": self.region}
        if self.ver:
            data["ver"] = self.ver
        try:
            if load_identity(self.state_dir) == {k: v for k, v in data.items() if v}:
                return
            write_atomic(self.state_dir / IDENTITY_FILE, json.dumps(data))
        except OSError as exc:
            log.warning("Geraete-Identitaet nicht speicherbar: %s", exc)

    def _learn_identity(self, topic: str) -> None:
        """UID aus dem Topic des Roboters lernen (/query|status|recv/<did>/<uid>/<model>/<region>/).

        Wichtig, weil der Roboter nach einem Neustart Upload-URLs anfordern
        kann, bevor dev_start die UID geliefert hat. Eine bekannte UID wird nie
        ueberschrieben.
        """
        parts = [p for p in topic.split("/") if p]
        if len(parts) < 5 or parts[0] not in ("query", "status", "recv"):
            return
        did, uid = parts[1], parts[2]
        if self.did not in ("", "unknown") and did != self.did:
            return
        if not self.model:  # weiterer Roboter, dessen dev_start noch aussteht
            self.uid, self.model, self.region = uid or self.uid, parts[3], parts[4]
            log.info("Modell aus Topic gelernt: %s (did=%s)", self.model, did)
            self.save_identity()
            return
        if self.uid or not uid:
            return
        if self.did in ("", "unknown"):
            self.did = did
        self.uid = uid
        log.info("UID aus Topic gelernt: %s (did=%s)", uid, did)
        self.save_identity()

    on_map_frame = None  # optional: Callable[[str], Any], bekommt jeden neuen Live-Kartenframe

    def _map_frame_seen(self, text: str) -> None:
        hook = self.on_map_frame
        if hook is None:
            return
        now = time.monotonic()
        if now - getattr(self, "_frame_hook_t", 0.0) < 2.0:  # hoechstens alle 2 s
            return
        self._frame_hook_t = now
        try:
            hook(text)
        except Exception:
            log.debug("Live-Frame-Hook fehlgeschlagen", exc_info=True)

    async def on_message(self, topic: str, payload: bytes) -> None:
        self._learn_identity(topic)
        if topic.startswith("/query/"):
            await self._handle_query(payload)
        elif topic.startswith("/status/"):
            await self._handle_status(payload)
        elif topic.startswith("/pair/"):
            await self._handle_pair(payload)
        elif topic.startswith("/recv/"):
            await self._handle_recv(payload)
        elif topic.startswith("/w/"):
            self.last_seen = time.time()

    async def _handle_pair(self, payload: bytes) -> None:
        msg, data = _envelope(payload)
        if data.get("method") == "dev_start":
            p = data.get("params")
            if not isinstance(p, dict):
                p = {}
            self.ver = p.get("ver") or self.ver
            if p.get("uid"):
                self.uid = str(p["uid"])
            if p.get("model"):
                self.model = str(p["model"])
            if p.get("did") and self.did in ("", "unknown"):
                self.did = str(p["did"])
            log.info("dev_start: ver=%s uid=%s model=%s domain=%s", p.get("ver"), p.get("uid"), p.get("model"), p.get("domain"))
            self.save_identity()
            # Die Cloud antwortet mit einem leeren Ergebnis.
            await self._publish(self.result_topic, json.dumps({"id": msg.get("id", 0)}))
            self._start_poll()

    async def _handle_status(self, payload: bytes) -> None:
        self.last_seen = time.time()
        _, data = _envelope(payload)
        method = data.get("method")
        params = data.get("params")
        changed = False
        if method == "properties_changed" and isinstance(params, list):
            for p in params:
                try:
                    key = f"{p['siid']}.{p['piid']}"
                except Exception:
                    continue
                if key == "4.50":
                    self.auto_switch.update(parse_auto_switch(p.get("value")))
                if self.props.get(key) != p.get("value"):
                    self.props[key] = p.get("value")
                    changed = True
                    if key == TASK_STATUS:
                        self._task_changed(p.get("value"))
                    if key == "6.1" and isinstance(p.get("value"), str):
                        self._map_frame_seen(p["value"])
        elif method == "props" and isinstance(params, dict):
            self.extra.update(params)
            changed = True
        elif method == "_otc.info" and isinstance(params, dict):
            self.info = params
            self.ver = (params.get("params") or {}).get("fw_ver") or self.ver
            self.save_identity()
            changed = True
        elif method == "_sync.update_vacuum_mapinfo" and isinstance(params, dict):
            self.map_info = params.get("map_info")
            changed = True
        elif method is not None and isinstance(params, dict):
            self.extra[method] = params
            changed = True
        if changed:
            await self._notify()

    async def _handle_recv(self, payload: bytes) -> None:
        msg, data = _envelope(payload)
        result = data.get("result")
        rid = msg.get("id")
        if rid in self._pending:
            fut = self._pending.pop(rid)
            if not fut.done():
                fut.set_result(result)
            # Antworten (code/out) mitschreiben, damit Fehler des Roboters im Eventlog sichtbar sind.
            events.add("command_result", did=self.did, id=rid, result=events.payload(result))
        # get_properties liefert [{siid,piid,value,code}] -> direkt in den Zustand
        changed = False
        properties = []
        if isinstance(result, list):
            for item in result:
                if (isinstance(item, dict) and item.get("code") == 0
                        and "siid" in item and "piid" in item and "value" in item):
                    key = f"{item['siid']}.{item['piid']}"
                    if key == "4.50":
                        self.auto_switch.update(parse_auto_switch(item["value"]))
                    if self.props.get(key) != item["value"]:
                        self.props[key] = item["value"]
                        changed = True
                        if key == TASK_STATUS:
                            self._task_changed(item["value"])
                    # A get reply updates our cache but is not a robot status
                    # push. HACS subscribes only to /status/, not /recv/.
                    # Send genuine successful values even when our own cache
                    # already matches, so a stale subscriber can catch up.
                    # Maps require the broker's frame transform; leave that
                    # path alone rather than injecting a raw reply as a push.
                    if item["siid"] != 6:
                        properties.append(item)
        if changed:
            await self._notify()
        if properties:
            await self._publish(self.status_topic, json.dumps({
                "data": {"method": "properties_changed", "params": properties}
            }))
        if isinstance(result, dict) and "code" in result:
            log.debug("Ergebnis %s: %s", rid, result)

    async def _handle_query(self, payload: bytes) -> None:
        msg, data = _envelope(payload)
        method = data.get("method")
        mid = msg.get("id", data.get("id", 0))
        params = data.get("params") or {}

        if method == "local.query_time":
            await self._publish(
                self.result_topic, json.dumps({"id": mid, "method": "local.time", "params": int(time.time())})
            )
            return

        if method and str(method).startswith("_sync."):
            log.info("Sync-Anfrage: %s %s", method, params)
            events.add("sync_request", did=self.did, method=method, params=params)
        if method == "_sync.gen_presigned_url" and isinstance(params, dict):
            suffix = params.get("suffix") or "upload.bin"
            entry = self._upload_entry(
                self._pack_name(suffix), prefix="device-log/pack/000000"
            )
            log.info("Upload-URL (Log): %s", entry.get("url"))
            await self._publish(self.result_topic, json.dumps({"id": mid, "result": {suffix: entry}}))
            return

        if method == "_sync.gen_tmp_presigned_url" and isinstance(params, dict):
            idx = params.get("indexes") or []
            urls = []
            if not self.uid:
                log.warning("Presigned-URL angefragt, UID noch unbekannt – Uploads landen unter ali_dreame/<did>/")
            for i in idx:
                # Ohne UID kein leeres Segment ("ali_dreame//<did>/<n>") erzeugen.
                name = "/".join(p for p in ("ali_dreame", str(self.uid), str(self.did), str(i)) if p)
                urls.append(self._upload_entry(name, index=i))
            if not self.upload_base:
                log.warning(
                    "Presigned-URL angefragt, aber lan_ip/upload_port fehlen – "
                    "der Roboter kann die Karte nicht hochladen"
                )
            elif urls:
                log.info("Upload-URLs erzeugt: %d, z.B. %s", len(urls), urls[0].get("url"))
            events.add("presigned_urls", did=self.did, indexes=idx, base=self.upload_base)
            await self._publish(self.result_topic, json.dumps({"id": mid, "result": {"urls": urls}}))
            return

        log.debug("Query unbeantwortet: %s %s", method, params)

    def _upload_entry(
        self, name: str, index: int | None = None, prefix: str = "iot/tmp/000000"
    ) -> dict[str, Any]:
        """Antwortobjekt wie in der echten Cloud.

        Wichtig: Der Roboter ordnet die Upload-URLs ueber das Feld ``index``
        den Kartendateien zu. Fehlt es, werden die URLs verworfen und es
        kommt nie ein Upload zustande.
        """
        if not self.upload_base:
            return {"ok": False, "obj_name": name}
        expires = int(time.time()) + 3600
        # Query-Parameter wie bei einer echten OSS-Presigned-URL. Der Roboter
        # bzw. das OSS-SDK wertet sie ggf. aus; unser Upload-Server ignoriert
        # sie einfach.
        query = (
            f"Expires={expires}"
            f"&OSSAccessKeyId=local"
            f"&Signature=local"
        )
        entry: dict[str, Any] = {
            # Gleiche Pfadform wie die echte OSS-URL:
            # https://dreame-eu.iot.dreame.tech/<prefix>/ali_dreame/...
            "url": f"{self.upload_base}/{prefix}/{name}?{query}",
            "method": "PUT",
            "ok": True,
            "obj_name": name,
            "expires_time": expires,
            "pwd": secrets.token_urlsafe(16),
        }
        if index is not None:
            entry["index"] = int(index)
        return entry

    def _pack_name(self, suffix: str) -> str:
        now = time.localtime()
        folder = "/".join(
            p for p in (
                "ali_dreame", str(now.tm_year), f"{now.tm_mon:02d}", f"{now.tm_mday:02d}", str(self.uid)
            ) if p
        )
        return f"{folder}/{self.did}_{now.tm_hour:02d}{now.tm_min:02d}{now.tm_sec:02d}.{suffix}"

    # ----------------------------------------------------------------- commands
    async def send(self, method: str, params: Any, timeout: float = 8.0) -> Any:
        self._mid += 1
        rid = self._id = self._id + 1
        body = {
            "mid": self._mid,
            "did": self.did,
            "id": rid,
            "method": method,
            "from": "userIot",
            "params": params,
        }
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        log.info("-> %s", method)
        events.add("command", did=self.did, method=method, id=rid, params=events.payload(params))
        try:
            if not await self._publish(self.ctrl_topic, json.dumps(body)):
                raise RobotOffline()
            if method == "action" and starts_new_path(params):
                self.clear_map_path()
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            raise RobotTimeout(method) from None
        finally:
            self._pending.pop(rid, None)  # auch bei Abbruch der Aufgabe

    def _task_changed(self, value: Any) -> None:
        """Mit einer neuen Aufgabe beginnt eine neue Spur, egal ob App, HA, Zeitplan oder Taste sie startet."""
        try:
            status = int(value)
        except (TypeError, ValueError):
            return
        if status == TASK_DONE:
            self._task_done = True
            self._keep_move()
        elif self._task_done and status in TASK_RUNNING:
            self._task_done = False
            self.clear_map_path()

    def add_map_path(self, segment: Any, position: tuple[int, int] | None = None) -> None:
        """Pfadsegment (``tr``) und Position eines Live-Frames an die gefahrene Spur anhaengen.

        Der Roboter meldet in ``tr`` nur die Reinigung. Frames ohne ``tr`` sammeln deshalb ihre Position
        als Fahrt. Setzt das naechste Spurstueck den letzten Strich fort (L/l), war es keine.
        """
        if isinstance(segment, str) and segment and not self.map_path.endswith(segment):
            if segment[0] in "Ll":
                self._move = []
                if max(map(self.map_path_full.rfind, "MWS")) < self.map_path_full.rfind(MOVE):
                    # Nachzuegler nach dem Ende der Aufgabe: am letzten Reinigungspunkt fortsetzen
                    strokes = path_strokes(self.map_path)
                    if strokes:
                        kind, pts = strokes[-1]
                        self._append_full_path(f"{kind}{pts[-1][0]},{pts[-1][1]}")
            else:
                self._keep_move(position)
            self.map_path = trim_path(self.map_path + segment)
            self._append_full_path(segment)
        elif position:
            if not self._move:
                self._move = [self._position or position]
            if math.dist(self._move[-1], position) >= MOVE_STEP:
                self._move.append(position)
        self._position = position or self._position

    def _move_path(self) -> str:
        """Laufende Fahrt ohne Reinigung als Spurstueck."""
        if len(self._move) < 2:
            return ""
        last = self._move[0]
        text = f"{MOVE}{last[0]},{last[1]}"
        for point in self._move[1:]:
            text += f"{MOVE if math.dist(last, point) > MOVE_GAP else 'l'}{point[0]},{point[1]}"
            last = point
        return text

    def _keep_move(self, end: tuple[int, int] | None = None) -> None:
        """Gesammelte Fahrt in die Spur der Web-Anzeige uebernehmen (nicht in ``map_path`` fuer HA)."""
        if end and self._move and end != self._move[-1]:
            self._move.append(end)
        text = self._move_path()
        self._move = []
        if text:
            self._append_full_path(text)

    def path_for_display(self) -> str:
        return (self.map_path_full or self.map_path) + self._move_path()

    def _append_full_path(self, segment: str) -> None:
        full = self.map_path_full + segment
        trimmed = trim_path(full, FULL_PATH_LIMIT, FULL_PATH_KEEP)
        self.map_path_full = trimmed
        self._path_new += segment
        self._path_rewrite |= trimmed != full
        if self._path_timer is None:
            try:
                self._path_timer = asyncio.get_running_loop().call_later(PATH_SAVE_DELAY, self.save_map_path)
            except RuntimeError:  # ausserhalb des Event-Loops gibt es kein Spaeter
                self.save_map_path()

    def _cancel_path_timer(self) -> None:
        if self._path_timer is not None:
            self._path_timer.cancel()
            self._path_timer = None

    def save_map_path(self) -> None:
        """Gesammelte Pfadstuecke schreiben: gebuendelt, damit SD-Karten nicht bei jedem Frame arbeiten."""
        if self._task_done:  # Rueckfahrt zur Station: nach ihr kommt kein Spurstueck mehr
            self._keep_move()
        self._cancel_path_timer()
        if not self._path_new:
            return
        full_file = self.state_dir / "map_path_full.txt"
        try:
            write_atomic(self.state_dir / "map_path.txt", self.map_path)
            if self._path_rewrite or not full_file.exists():
                write_atomic(full_file, self.map_path_full)
            else:  # nur anhaengen, nicht die ganze Spur neu schreiben
                with full_file.open("a") as f:
                    f.write(self._path_new)
            self._path_new, self._path_rewrite = "", False
        except OSError as exc:  # beim naechsten Pfadstueck noch einmal, dann vollstaendig
            self._path_rewrite = True
            log.debug("Fahrspur nicht gespeichert: %s", exc)

    def clear_map_path(self) -> None:
        """Gesammelte Spur verwerfen (siehe ``starts_new_path`` und ``_task_changed``)."""
        self._cancel_path_timer()
        self.map_path = ""
        self.map_path_full = ""
        self._move = []
        self._path_new, self._path_rewrite = "", False
        for name in ("map_path.txt", "map_path_full.txt"):
            try:
                (self.state_dir / name).unlink()
            except OSError:
                pass

    async def action(self, name: str, value: Any = None, piid: int | None = None) -> Any:
        a = ACTIONS.get(str(name).upper())
        if not a:
            raise invalid("action", f"Unbekannte Action {name}")
        params: dict[str, Any] = {"did": self.did, "siid": a["siid"], "aiid": a["aiid"]}
        params["in"] = [] if piid is None else [{"piid": piid, "value": value}]
        return await self.send("action", params)

    def mode_name(self) -> str | None:
        value = self.get("CLEANING_MODE")
        names = {v: k for k, v in self.profile.mode_values.items()}
        return (names.get(value) or "").lower() or None

    def cleangenius_name(self) -> str | None:
        """off / routine_cleaning / deep_cleaning; None, wenn der Roboter keinen Wert meldet."""
        try:
            value = int(self.auto_switch.get(CLEANGENIUS_KEY))
        except (TypeError, ValueError):
            return None
        return CLEANGENIUS_NAMES.get(max(value, 0))

    def cleangenius_mode_name(self) -> str | None:
        try:
            value = int(self.get("CLEANGENIUS_MODE"))
        except (TypeError, ValueError):
            return None
        return CLEANGENIUS_MODE_NAMES.get(value)

    def water_name(self) -> str | None:
        if self.profile.wetness:
            name = wetness_name(self.get("WETNESS_LEVEL"))
            if name:
                return name
        return (WATER_NAMES.get(self.get("WATER_VOLUME")) or "").lower() or None

    def customized_cleaning(self) -> bool | None:
        """Individuelle Reinigung (Property 4.26, bei Tasshack ``CUSTOMIZED_CLEANING``); None = unbekannt."""
        value = self.get("CUSTOMIZED_CLEANING")
        try:
            return bool(int(value))
        except (TypeError, ValueError):
            return None

    def cleangenius_active(self) -> bool:
        """CleanGenius an (Routine oder gruendlich). Tasshack: ``customized_cleaning`` gilt dann nicht."""
        name = self.cleangenius_name()
        return bool(name) and name != "off"

    def wetness_value(self) -> int | None:
        """Feuchtigkeitswert 1..32 (nur Modelle mit WETNESS_LEVEL)."""
        if not self.profile.wetness:
            return None
        try:
            v = int(self.get("WETNESS_LEVEL"))
        except (TypeError, ValueError):
            return None
        return v if 1 <= v <= WETNESS_MAX else None

    async def set_named(self, prop: str, value: Any) -> Any:
        """Property per Namen (z. B. "sweeping") oder Zahl setzen, modellabhaengig codiert."""
        if prop == "CUSTOMIZED_CLEANING":
            if self.cleangenius_active():
                raise Problem("cleangenius_active", "Individuelle Reinigung ist bei eingeschaltetem CleanGenius nicht verfügbar")
            if isinstance(value, str):
                value = {"true": 1, "false": 0, "1": 1, "0": 0}.get(value.lower())
            if value is None or int(value) not in (0, 1):
                raise invalid("CUSTOMIZED_CLEANING", "Individuelle Reinigung: nur Ein oder Aus")
            return await self.set_property(prop, int(value))
        if prop == "WETNESS_LEVEL" and self.profile.wetness:
            try:
                level = int(value)
            except (TypeError, ValueError):
                raise invalid("WETNESS_LEVEL", "Feuchtigkeit muss eine Zahl von 1 bis 32 sein") from None
            if not 1 <= level <= WETNESS_MAX:
                raise invalid("WETNESS_LEVEL", "Feuchtigkeit nur von 1 bis 32")
            res = await self.set_property("WETNESS_LEVEL", level)
            # WATER_VOLUME (1..3) bleibt konsistent, wie bei den benannten Stufen.
            await self.set_property("WATER_VOLUME", {"low": 1, "medium": 2, "high": 3}[wetness_name(level)])
            return res
        if prop == "CLEANGENIUS":
            return await self.set_cleangenius(value)
        if prop == "CLEANGENIUS_MODE" and isinstance(value, str):
            value = CLEANGENIUS_MODE_VALUES.get(value.lower(), value)
        if isinstance(value, str):
            key = value.upper()
            if prop == "SUCTION_LEVEL":
                value = SUCTION.get(key, value)
            elif prop == "CLEANING_MODE":
                value = self.profile.mode_values.get(key, value)
            elif prop == "WATER_VOLUME":
                if self.profile.wetness and value.lower() in WETNESS_VALUES:
                    # Wie Tasshack den Feuchtigkeitswert setzen; WATER_VOLUME
                    # (1..3) bleibt konsistent.
                    res = await self.set_property("WETNESS_LEVEL", WETNESS_VALUES[value.lower()])
                    await self.set_property("WATER_VOLUME", WATER.get(key, value))
                    return res
                value = WATER.get(key, value)
        return await self.set_property(prop, value)

    async def set_cleangenius(self, value: Any) -> Any:
        """CleanGenius wie Tasshack setzen: AUTO_SWITCH_SETTINGS {"k":"SmartHost","v":n}."""
        if isinstance(value, str) and not value.isdigit():
            if value.lower() not in CLEANGENIUS_VALUES:
                raise invalid("CLEANGENIUS", f"Unbekannter CleanGenius-Wert {value}")
            value = CLEANGENIUS_VALUES[value.lower()]
        value = int(value)
        if value not in CLEANGENIUS_NAMES:
            raise invalid("CLEANGENIUS", f"Unbekannter CleanGenius-Wert {value}")
        payload = json.dumps({"k": CLEANGENIUS_KEY, "v": value}, separators=(",", ":"))
        res = await self.set_property("AUTO_SWITCH_SETTINGS", payload)
        results = res if isinstance(res, list) else [res]
        if all(not isinstance(r, dict) or r.get("code") in (0, None) for r in results):
            self.auto_switch[CLEANGENIUS_KEY] = value
        return res

    async def set_property(self, prop: str, value: Any) -> Any:
        p = PROPS.get(prop)
        if not p:
            raise invalid("property", f"Unbekannte Property {prop}")
        return await self.send(
            "set_properties", [{"did": self.did, "siid": p["siid"], "piid": p["piid"], "value": value}]
        )

    def upload_root(self) -> Path:
        return upload_root(self.data_dir, self.uid, self.did)

    def saved_map_id(self) -> int | None:
        """ID der gespeicherten Karte aus der hochgeladenen Map-Liste (curr_id)."""
        curr = self.maps.listing()[1]
        if curr:
            return curr
        try:
            data = json.loads((self.upload_root() / "8").read_text())
            if isinstance(data, list) and data and data[0].get("id"):
                return int(data[0]["id"])
        except Exception:
            pass
        return None

    async def ensure_saved_map(self, map_id: int | None = None) -> None:
        """Vor Raum-/Zonenreinigung die gespeicherte Karte (oder ``map_id``) aktiv setzen.

        Der Roboter verliert gelegentlich die Kartenauswahl und startet dann
        jede Reinigung auf einer neuen, leeren Karte (Live-Frame: curid != 24,
        cleanset nur mit Raum 1/2). Raum- und Zonenreinigung enden dann nach
        ~15 s mit Fehler "route". Die Auswahl (siid 6/aiid 2, {"sm":{},
        "mapid":id}) ist idempotent und wird deshalb immer vorher gesendet.
        """
        map_id = map_id or self.saved_map_id()
        if not map_id:
            return
        value = json.dumps({"sm": {}, "mapid": map_id}, separators=(",", ":"))
        try:
            result = await self.raw_action(6, 2, [{"piid": 4, "value": value}])
            log.info("Karte %s vor Reinigung ausgewaehlt: %s", map_id, result)
            events.add("map_select", did=self.did, map_id=map_id, result=json.dumps(result)[:200])
            await asyncio.sleep(1.5)
        except Exception as exc:
            log.warning("Kartenauswahl %s fehlgeschlagen: %s", map_id, exc)

    async def raw_action(self, siid: int, aiid: int, in_params: list[dict] | None = None) -> Any:
        params = {"did": self.did, "siid": siid, "aiid": aiid, "in": in_params or []}
        return await self.send("action", params)

    async def get_properties(self, names: list[str]) -> Any:
        items = []
        for n in names:
            p = PROPS.get(n)
            if p:
                items.append({"did": self.did, "siid": p["siid"], "piid": p["piid"]})
        return await self.send("get_properties", items)

    async def poll_all(self) -> None:
        """Relevante Properties in kleinen Bloecken abfragen."""
        for i in range(0, len(POLL_PROPS), 12):
            try:
                await self.get_properties(POLL_PROPS[i : i + 12])
            except Exception as exc:  # pragma: no cover
                log.debug("Abfrageblock %d fehlgeschlagen: %s", i, exc)
                break

    # -------------------------------------------------------------- state view
    def get(self, prop: str, default: Any = None) -> Any:
        p = PROPS.get(prop)
        if not p:
            return default
        return self.props.get(f"{p['siid']}.{p['piid']}", default)

    def snapshot(self, props: bool = True) -> dict[str, Any]:
        """Zustand fuer Web-UI und Home Assistant; ``props`` mit allen Properties ausser der Live-Karte."""
        state_code = self.get("STATE")
        error_code = self.get("ERROR")
        state_name = STATE_NAMES.get(state_code, "UNKNOWN") if state_code is not None else "UNKNOWN"
        return {
            "did": self.did,
            "uid": self.uid,
            "model": self.model,
            "region": self.region,
            "online": self.online,
            "ver": self.ver,
            "state_code": state_code,
            "state": state_name,
            "ha_state": HA_STATE.get(state_name, "idle"),
            "error_code": error_code,
            "error": ERROR_NAMES.get(error_code) if error_code else None,
            "error_title": error_text(error_code)["title"],
            "error_desc": error_text(error_code)["desc"],
            "error_texts": known_error_texts(error_code),
            "error_image": f"api/error_image/{error_code}" if error_code in ERROR_IMAGES else None,
            "battery": self.get("BATTERY_LEVEL"),
            "charging": self.get("CHARGING_STATUS"),
            "cleaned_area": self.get("CLEANED_AREA"),
            "cleaning_time": self.get("CLEANING_TIME"),
            "suction": (SUCTION_NAMES.get(self.get("SUCTION_LEVEL")) or "").lower() or None,
            "water": self.water_name(),
            "wetness": self.wetness_value(),
            "suction_level": self.get("SUCTION_LEVEL"),
            "customized_cleaning": self.customized_cleaning(),
            "customized_cleaning_available": not self.cleangenius_active(),
            "mode": self.mode_name(),
            "mode_options": self.profile.mode_options,
            "cleangenius": self.cleangenius_name(),
            "cleangenius_available": self.cleangenius_name() is not None or self.profile.cleangenius,
            "cleangenius_mode": self.cleangenius_mode_name(),
            "main_brush": self.get("MAIN_BRUSH_LEFT"),
            "side_brush": self.get("SIDE_BRUSH_LEFT"),
            "filter": self.get("FILTER_LEFT"),
            "sensor": self.get("SENSOR_DIRTY_LEFT"),
            "total_area": self.get("TOTAL_CLEANED_AREA"),
            "total_time": self.get("TOTAL_CLEANING_TIME"),
            "total_count": self.get("CLEANING_COUNT"),
            "ota_state": self.extra.get("ota_state"),
            "info": self.info,
            **({"props": {name: self.get(name) for name in PROPS if name != "MAP_DATA"}} if props else {}),
        }

    async def _notify(self) -> None:
        for cb in self.listeners:
            try:
                await cb()
            except Exception:  # pragma: no cover
                log.exception("Listener-Fehler")
