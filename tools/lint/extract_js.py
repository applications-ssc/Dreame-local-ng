#!/usr/bin/env python3
"""Schreibt das in web.py eingebettete JavaScript je Seite nach tools/lint/build/ (fuer ESLint)."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "dreame_local" / "app"))
import web

# Namen aus dem gemeinsamen Teil: nicht jede Seite braucht alle davon.
SHARED = re.findall(r"^(?:async function|function|const|let) ([\w$]+)", web.COMMON_JS, re.M)


def main() -> None:
    build = HERE / "build"
    build.mkdir(exist_ok=True)
    pages = {n: v for n, v in vars(web).items() if n == "PAGE" or (n.endswith("_PAGE") and isinstance(v, str))}
    for name, html in pages.items():
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)
        if not scripts:
            raise SystemExit(f"{name}: kein <script> gefunden")
        target = build / f"{name.lower()}.js"
        target.write_text(f"/* exported {', '.join(SHARED)} */\n" + "\n".join(scripts), encoding="utf-8")
        print(target.relative_to(HERE.parents[1]))


if __name__ == "__main__":
    main()
