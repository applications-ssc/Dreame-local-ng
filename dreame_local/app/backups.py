"""Sicherungskarten des Roboters (Archiv-Slots 100 und hoeher).

Der Roboter laedt Kartensicherungen als bzip2-komprimiertes tar hoch
(``<map_id>/map_status.json``, ``divide/<map_id>/segmented_map_color.png`` ...).
Dieses Modul listet sie und liefert einzelne Bilder; es veraendert nichts.
"""
from __future__ import annotations

import bz2
import io
import re
import tarfile
from pathlib import Path

ARCHIVE_DIR = "map_archive"
MIN_BACKUP_SLOT = 100
_FILE_RE = re.compile(r"^\d{8}T\d{6}Z_\d{2}\.bin$")
_STAMP_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z")
PREFERRED = ("segmented_map_color.png", "ori_slam_map.png", "slam_map_ori.png", "dec_map_large.png")


def _open(path: Path) -> tarfile.TarFile:
    return tarfile.open(fileobj=io.BytesIO(bz2.decompress(path.read_bytes())))


def _stamp(name: str) -> str:
    m = _STAMP_RE.match(name)
    return f"{m[1]}-{m[2]}-{m[3]}T{m[4]}:{m[5]}:{m[6]}Z" if m else ""


def list_backups(data_dir: Path, did: str) -> list[dict]:
    """Alle Sicherungen eines Geraets, neueste zuerst. Defekte Dateien werden uebersprungen."""
    base = Path(data_dir) / ARCHIVE_DIR / str(did)
    out: list[dict] = []
    if not base.is_dir():
        return out
    for slot_dir in base.iterdir():
        if not (slot_dir.name.isdigit() and int(slot_dir.name) >= MIN_BACKUP_SLOT and slot_dir.is_dir()):
            continue
        for f in slot_dir.glob("*.bin"):
            if not _FILE_RE.match(f.name):
                continue
            try:
                with _open(f) as tar:
                    names = [m.name for m in tar.getmembers() if m.isfile()]
            except Exception:
                continue
            images = sorted(n for n in names if n.lower().endswith(".png"))
            ids = sorted({n.split("/")[0] for n in names if n.split("/")[0].isdigit()}
                         | {n.split("/")[1] for n in names if n.startswith("divide/") and n.count("/") >= 2})
            images.sort(key=lambda n: (PREFERRED.index(n.rsplit("/", 1)[-1]) if n.rsplit("/", 1)[-1] in PREFERRED else 99, n))
            out.append({
                "slot": slot_dir.name, "file": f.name, "time": _stamp(f.name),
                "size": f.stat().st_size, "map_ids": ids, "images": images,
            })
    out.sort(key=lambda e: (e["time"], e["slot"], e["file"]), reverse=True)
    return out


def read_image(data_dir: Path, did: str, slot: str, file: str, member: str) -> bytes | None:
    """Ein PNG aus einer Sicherung; None bei unbekanntem Namen (kein Pfad ausserhalb des tar)."""
    if not (str(slot).isdigit() and int(slot) >= MIN_BACKUP_SLOT and _FILE_RE.match(file or "")):
        return None
    path = Path(data_dir) / ARCHIVE_DIR / str(did) / str(slot) / file
    if not path.is_file() or not str(member).lower().endswith(".png"):
        return None
    try:
        with _open(path) as tar:
            for m in tar.getmembers():
                if m.isfile() and m.name == member:
                    f = tar.extractfile(m)
                    return f.read() if f else None
    except Exception:
        return None
    return None
