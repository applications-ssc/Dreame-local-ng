"""Quelltexte der Web-UI fuer Strukturpruefungen (kein Test)."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1] / "dreame_local" / "app"
WEBUI = APP / "webui"


def read(name: str) -> str:
    return (WEBUI / name).read_text(encoding="utf-8")


PAGES = sorted(WEBUI.glob("pages/*.html"))
SCRIPTS = sorted(WEBUI.glob("static/js/**/*.js"))
STYLES = sorted(WEBUI.glob("static/css/*.css"))
# Alles, was im Browser landet, dazu der Server-Teil (Routen, Aktionen).
UI = "\n".join(p.read_text(encoding="utf-8") for p in [WEBUI / "shell.html", WEBUI / "icons.svg", *PAGES, *STYLES, *SCRIPTS])
SERVER = "\n".join((APP / name).read_text(encoding="utf-8") for name in ("web.py", "mapmodel.py", "robot_actions.py"))
SRC = SERVER + UI


def run_module(body: str):
    """``body`` in Node gegen die DOM-freien Module unter ``static/js/lib`` ausfuehren; liefert ``out`` zurueck.

    Kopie mit ``package.json``, damit auch aeltere Node-Versionen die Dateien als ES-Module laden.
    """
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("node nicht installiert")
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(WEBUI / "static" / "js" / "lib", Path(tmp) / "lib")
        (Path(tmp) / "package.json").write_text('{"type":"module"}')
        (Path(tmp) / "test.js").write_text(body + "\nconsole.log(JSON.stringify(out));", encoding="utf-8")
        res = subprocess.run([node, "test.js"], cwd=tmp, capture_output=True, text=True, timeout=30)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)
