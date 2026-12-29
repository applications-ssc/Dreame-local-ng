"""Seiten der Web-UI aus den Dateien unter ``webui/`` zusammensetzen.

``shell.html`` ist der gemeinsame Rahmen, ``pages/<name>.html`` der Inhalt einer Seite. CSS und
JavaScript (ES-Module, ohne Build-Schritt) liegen unter ``static/`` und werden so ausgeliefert, wie
sie sind. Alle URLs sind relativ, damit sie auch hinter HA-Ingress stimmen.

``static/js/lib/`` ist frei von DOM-Zugriffen und kann in ein anderes Frontend uebernommen werden.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "webui"
STATIC = ROOT / "static"

# Seite -> (URL-Pfad, Titel, Klasse am body)
PAGES = {
    "home": ("/", "Dreame Local NG", "home-page"),
    "rooms": ("/rooms", "Karte &amp; Räume – Dreame Local NG", "rooms-page"),
    "shortcuts": ("/shortcuts", "Raumlisten – Dreame Local NG", "shortcuts-page"),
    "backups": ("/backups", "Sicherungen – Dreame Local NG", "backups-page"),
    "diagnostics": ("/diagnostics", "Diagnose &amp; Ereignisse – Dreame Local NG", "diag-page"),
}

_IMPORT = re.compile(r"^import [^']*'(\.[^']+)';", re.M)


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _icon(match: re.Match) -> str:
    return f'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-{match[1]}"/></svg>'


def scripts(page: str) -> list[str]:
    """Skript der Seite und alle Module, die es direkt oder mittelbar importiert (relativ zu ``static``)."""
    found: list[str] = []
    todo = [STATIC / "js" / f"{page}.js"]
    while todo:
        path = todo.pop(0)
        name = path.relative_to(STATIC).as_posix()
        if name not in found:
            found.append(name)
            todo += [(path.parent / ref).resolve() for ref in _IMPORT.findall(path.read_text(encoding="utf-8"))]
    return found


def _assets(page: str) -> str:
    # modulepreload: alle Module sofort laden statt Ebene fuer Ebene (spuerbar ueber entfernte Zugaenge).
    main, *modules = scripts(page)
    return "\n".join([
        *(f'<link rel="stylesheet" href="static/css/{name}.css">' for name in ("base", page)),
        *(f'<link rel="modulepreload" href="static/{name}">' for name in modules),
        f'<script type="module" src="static/{main}"></script>',
    ])


def render(page: str) -> str:
    _path, title, body_class = PAGES[page]
    parts = {
        "TITLE": title,
        "BODYCLASS": body_class,
        "ASSETS": _assets(page),
        "SPRITE": _read("icons.svg"),
        "BODY": re.sub(r"@@i:([a-z-]+)@@", _icon, _read(f"pages/{page}.html")),
        **{f"CUR_{name.upper()}": ' aria-current="page"' if name == page else "" for name in PAGES},
    }
    return re.sub(r"@@([A-Z_]+)@@", lambda m: parts[m[1]], _read("shell.html"))
