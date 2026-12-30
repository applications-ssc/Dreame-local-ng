"""Dateien so schreiben, dass nach einem Abbruch nie ein halber Stand liegen bleibt."""
from __future__ import annotations

import os
from pathlib import Path


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)
