"""Quelltexte der Web-UI fuer Strukturpruefungen (kein Test)."""
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"
WEBUI = APP / "webui"


def read(name: str) -> str:
    return (WEBUI / name).read_text(encoding="utf-8")


PAGES = sorted(WEBUI.glob("pages/*.html"))
SCRIPTS = sorted(WEBUI.glob("static/js/**/*.js"))
STYLES = sorted(WEBUI.glob("static/css/*.css"))
# Alles, was im Browser landet, dazu der Server-Teil (Routen, Aktionen).
UI = "\n".join(p.read_text(encoding="utf-8") for p in [WEBUI / "shell.html", WEBUI / "icons.svg", *PAGES, *STYLES, *SCRIPTS])
SERVER = (APP / "web.py").read_text(encoding="utf-8")
SRC = SERVER + UI
