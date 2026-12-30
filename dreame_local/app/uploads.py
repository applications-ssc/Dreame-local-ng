"""Hochgeladene Dateien annehmen und aufraeumen (``/data/uploads``)."""
from __future__ import annotations

import asyncio
import logging
import re
import tempfile
import time
from pathlib import Path

from aiohttp import web

log = logging.getLogger("upload")

# Bisher war kein Upload des Roboters groesser als 1 MB.
MAX_UPLOAD = 64 * 1024 * 1024
LOG_DAYS = 30
CLEAN_EVERY = 24 * 3600.0
# Namen aus Device._pack_name: ali_dreame/<Jahr>/<Monat>/<Tag>/[<uid>/]<did>_<HHMMSS>.<suffix>. Kartenslots
# (ali_dreame/<uid>/<did>/<slot>) passen nie dazu und werden deshalb nie geloescht.
_LOG = re.compile(r"ali_dreame/\d{4}/\d{2}/\d{2}/(?:[^/]+/)?[^/]+_\d{6}\.[^/]+")


async def receive(request: web.Request, target: Path) -> int:
    """Body nach ``target`` schreiben. Bei Abbruch oder zu grosser Datei bleibt der alte Stand."""
    if (request.content_length or 0) > MAX_UPLOAD:
        raise web.HTTPRequestEntityTooLarge(MAX_UPLOAD, request.content_length or 0)
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    # eigener Name je Upload: zwei gleichzeitige duerfen sich nicht vermischen
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name + ".", suffix=".part", delete=False) as f:
        tmp = Path(f.name)
        try:
            async for chunk in request.content.iter_chunked(65536):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise web.HTTPRequestEntityTooLarge(MAX_UPLOAD, size)
                f.write(chunk)
            f.close()
            tmp.chmod(0o644)  # NamedTemporaryFile legt 0600 an
            tmp.replace(target)
        except BaseException:  # auch bei Abbruch der Verbindung
            tmp.unlink(missing_ok=True)
            raise
    return size


def remove_partials(root: Path) -> int:
    """Reste abgebrochener Uploads; nur vor dem Start aufrufen, solange nichts hochgeladen wird."""
    count = 0
    for path in root.rglob("*.part"):
        if path.is_file():
            path.unlink(missing_ok=True)
            count += 1
    return count


def remove_old_logs(root: Path, now: float | None = None) -> int:
    """Roboter-Logs loeschen, die aelter als ``LOG_DAYS`` Tage sind, samt leer gewordener Datumsordner."""
    limit = (time.time() if now is None else now) - LOG_DAYS * 86400
    count = 0
    for path in root.glob("ali_dreame/[0-9][0-9][0-9][0-9]/[0-9][0-9]/[0-9][0-9]/**/*"):
        if not _LOG.fullmatch(path.relative_to(root).as_posix()):
            continue
        try:
            if not path.is_file() or path.stat().st_mtime >= limit:
                continue
            path.unlink()
            count += 1
            for folder in path.parents:
                if folder == root / "ali_dreame":
                    break
                folder.rmdir()  # scheitert, sobald ein Ordner nicht leer ist
        except OSError:
            continue
    return count


async def clean_forever(root: Path) -> None:
    while True:
        try:
            count = await asyncio.to_thread(remove_old_logs, root)
            if count:
                log.info("%d Roboter-Logs älter als %d Tage gelöscht", count, LOG_DAYS)
        except Exception as exc:  # Aufraeumen darf den Prozess nie beenden
            log.warning("Aufräumen der Uploads fehlgeschlagen: %s", exc)
        await asyncio.sleep(CLEAN_EVERY)
