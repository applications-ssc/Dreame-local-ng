"""Seiten der Web-UI aus den Dateien unter ``webui/`` zusammensetzen.

``shell.html`` ist der gemeinsame Rahmen, ``pages/<name>.html`` der Inhalt einer Seite. CSS und
JavaScript liegen unter ``static/``. Alle URLs sind relativ, damit sie auch hinter HA-Ingress stimmen.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "webui"

# Seite -> (URL-Pfad, Titel, Klasse am body)
PAGES = {
    "home": ("/", "Dreame Local NG", "home-page"),
    "rooms": ("/rooms", "Karte &amp; Räume – Dreame Local NG", "rooms-page"),
    "shortcuts": ("/shortcuts", "Raumlisten – Dreame Local NG", "shortcuts-page"),
    "backups": ("/backups", "Sicherungen – Dreame Local NG", "backups-page"),
    "diagnostics": ("/diagnostics", "Diagnose &amp; Ereignisse – Dreame Local NG", "diag-page"),
}


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _icon(match: re.Match) -> str:
    return f'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-{match[1]}"/></svg>'


def render(page: str) -> str:
    _path, title, body_class = PAGES[page]
    parts = {
        "TITLE": title,
        "BODYCLASS": body_class,
        "SPRITE": _read("icons.svg"),
        "BODY": re.sub(r"@@i:([a-z-]+)@@", _icon, _read(f"pages/{page}.html")),
        "CSS": _read("static/css/base.css") + _read(f"static/css/{page}.css"),
        "COMMON_JS": _read("static/js/common.js"),
        "PAGE_JS": _read(f"static/js/{page}.js"),
        **{f"CUR_{name.upper()}": ' aria-current="page"' if name == page else "" for name in PAGES},
    }
    return re.sub(r"@@([A-Z_]+)@@", lambda m: parts[m[1]], _read("shell.html"))
