"""Kleiner Ringpuffer fuer Diagnose-Ereignisse (Web-UI/API)."""
from __future__ import annotations

import json
import re
import time
from collections import deque
from typing import Any
from urllib.parse import parse_qsl

_EVENTS: deque[dict[str, Any]] = deque(maxlen=300)


def add(kind: str, **data: Any) -> None:
    now = time.time()
    ts = time.strftime("%H:%M:%S", time.localtime(now)) + ".%03d" % int(now % 1 * 1000)
    entry = {"ts": ts, "kind": kind, **data}
    _EVENTS.append(entry)


def all() -> list[dict[str, Any]]:
    return list(reversed(_EVENTS))


def clear() -> None:
    _EVENTS.clear()


PAYLOAD_LIMIT = 4000
_SECRET = re.compile(r"pass|pwd|token|secret|auth|cookie|sign|credential", re.I)


def redact(value: Any) -> Any:
    """Kopie mit maskierten Werten zu Schluesseln wie password/token/secret/auth (Login-Aufrufe)."""
    if isinstance(value, dict):
        return {k: ("***" if _SECRET.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def payload(value: Any, limit: int = PAYLOAD_LIMIT) -> Any:
    """Nutzlast fuer ein Ereignis: JSON (Text, Form oder Objekt) maskiert; zu lange Texte werden gekuerzt.

    Gibt ein Objekt zurueck, wenn die Eingabe sich als JSON lesen laesst und in ``limit`` passt, sonst Text.
    """
    if value is None or value == "" or value == b"":
        return None
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if isinstance(value, str):
        text = value.strip()
        try:
            value = json.loads(text)
        except ValueError:
            if "=" in text and "{" not in text:
                pairs = parse_qsl(text, keep_blank_values=True)
                if pairs:
                    value = dict(pairs)
            if isinstance(value, str):
                return text[:limit] + (" …" if len(text) > limit else "")
    value = redact(value)
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        text = str(value)
    return value if len(text) <= limit else text[:limit] + " …"
