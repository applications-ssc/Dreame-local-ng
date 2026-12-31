"""Web-UI ausliefern. Die Quellen liegen unter ``frontend/`` (Vue, Vite); ``npm run build`` legt die fertigen
Dateien nach ``webui/``, im Container erledigt das der Docker-Build.

Welche Seite zu einem Pfad gehoert, entscheidet der Browser: Alle Pfade liefern dieselbe ``index.html``.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent / "webui"
STATIC = ROOT / "static"  # Dateinamen enthalten einen Hash des Inhalts

# Dieselben Pfade kennt ``frontend/src/router/index.ts``.
PATHS = ("/", "/rooms", "/shortcuts", "/backups", "/diagnostics")

MISSING = ("Die Web-UI ist nicht gebaut. Im Ordner dreame_local/frontend: npm ci && npm run build\n"
           "The web UI has not been built. In dreame_local/frontend: npm ci && npm run build\n")


def index() -> str | None:
    """Startseite oder None, wenn die Oberflaeche nicht gebaut ist."""
    try:
        return (ROOT / "index.html").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
