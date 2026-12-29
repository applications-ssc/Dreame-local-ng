"""Tagesweise rotierte Diagnosedatei /data/api.log.

``api.log`` ist immer der laufende Tag. Um 00:00 Ortszeit wird sie in
``api_YYYY-MM-DD.log`` (abgelaufener Tag) umbenannt und neu angelegt.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

log = logging.getLogger("api")

KEEP_DAYS = 30
KEEP_FILES = 30  # archivierte Dateien, ohne die laufende api.log
_ARCHIVE = re.compile(r"api_(\d{4}-\d{2}-\d{2})\.log")


class ApiLog:
    def __init__(self, data_dir: Path) -> None:
        self.dir = data_dir
        self.path = data_dir / "api.log"

    def write(self, entry: dict[str, Any]) -> None:
        # Auch hier pruefen: der erste Aufruf nach Mitternacht kann vor run() liegen.
        self.rotate()
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def rotate(self, today: date | None = None) -> None:
        """Datei eines frueheren Tages umbenennen, neue anlegen, alte loeschen.

        Massgeblich ist der Tag des letzten Eintrags (mtime). So stimmt das
        Datum auch, wenn die Anwendung um Mitternacht nicht lief.
        """
        today = today or date.today()
        try:
            day = date.fromtimestamp(self.path.stat().st_mtime)
        except FileNotFoundError:
            self.path.touch()
            self.cleanup(today)
            return
        if day >= today:
            return
        target = self.dir / f"api_{day.isoformat()}.log"
        if target.exists():  # z. B. nach zurueckgestellter Uhr: nichts ueberschreiben
            with target.open("ab") as out:
                out.write(self.path.read_bytes())
            self.path.unlink()
        else:
            self.path.rename(target)
        self.path.touch()
        self.cleanup(today)

    def cleanup(self, today: date) -> None:
        archives = []
        for p in self.dir.glob("api_*.log"):
            m = _ARCHIVE.fullmatch(p.name)
            if not m:
                continue
            try:
                archives.append((date.fromisoformat(m[1]), p))
            except ValueError:  # kein gueltiges Datum: nicht unsere Datei
                continue
        archives.sort(reverse=True)
        oldest = today - timedelta(days=KEEP_DAYS)
        for i, (day, p) in enumerate(archives):
            if i >= KEEP_FILES or day < oldest:
                p.unlink(missing_ok=True)

    async def run(self) -> None:
        """Rotiert beim Start und danach um 00:00, auch ohne API-Aufrufe."""
        while True:
            try:
                self.rotate()
            except OSError as exc:
                log.warning("api.log nicht rotierbar: %s", exc)
            midnight = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
            # Hoechstens 1 h am Stueck, damit eine gestellte Uhr (NTP, Sommerzeit) auffaellt.
            await asyncio.sleep(min(max(midnight.timestamp() - time.time(), 0.05), 3600))
