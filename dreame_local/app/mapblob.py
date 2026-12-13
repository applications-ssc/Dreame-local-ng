"""Kartenblob (Base64/zlib, optional in ``mapstr``-Huelle) -> (raw, Breite, Hoehe, JSON-Teil)."""
from __future__ import annotations

import base64
import json
import zlib


def decode_map_text(text: str):
    text = text.strip()
    if not text:
        return None
    if text.startswith("{"):
        try:
            entries = json.loads(text).get("mapstr")
        except (ValueError, TypeError):
            return None
        if not isinstance(entries, list):
            return None
        for entry in entries:
            blob = entry.get("map") if isinstance(entry, dict) else None
            # Accept the same map-list wrapper as the cloud API, not
            # recursively nested wrappers or unrelated uploaded JSON.
            if isinstance(blob, str) and not blob.lstrip().startswith("{"):
                decoded = decode_map_text(blob)
                if decoded:
                    return decoded
        return None
    if "," in text:
        text = text.split(",", 1)[0]
    t = text.replace("_", "/").replace("-", "+")
    t += "=" * (-len(t) % 4)
    try:
        raw = zlib.decompress(base64.b64decode(t, validate=False))
    except Exception:
        return None
    if len(raw) < 27:
        return None
    width = int.from_bytes(raw[19:21], "little")
    height = int.from_bytes(raw[21:23], "little")
    image_end = 27 + width * height
    if width <= 0 or height <= 0 or len(raw) < image_end:
        return None
    try:
        info = json.loads(raw[image_end:].decode("utf-8"))
    except Exception:
        return None
    return raw, width, height, info
