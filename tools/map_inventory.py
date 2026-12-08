#!/usr/bin/env python3
"""Karten-Inventar eines Upload-Verzeichnisses (Slots 9 und 9.frame).

Aufruf: python3 tools/map_inventory.py /data/uploads/ali_dreame/<uid>/<did>
Gibt pro Karte Map-ID, Frame-Typ, Groesse, ris/fsm/rpur und Raumanzahl aus.
Keine Zugangsdaten; nur Karten-Metadaten.
"""
import base64, json, sys, zlib
from pathlib import Path


def decode(blob):
    t = blob.strip().replace("_", "/").replace("-", "+")
    raw = zlib.decompress(base64.b64decode(t + "=" * (-len(t) % 4)))
    w = int.from_bytes(raw[19:21], "little")
    h = int.from_bytes(raw[21:23], "little")
    try:
        info = json.loads(raw[27 + w * h:].decode("utf8"))
    except Exception:
        info = {}
    rooms = info.get("seg_inf") or {}
    from collections import Counter
    pix = Counter(raw[27:27 + w * h])
    pixels = {"n_werte": len(pix), "haeufigste": [v for v, _ in pix.most_common(12)]}
    return {
        "map_id": int.from_bytes(raw[0:2], "little"),
        "frame_id": int.from_bytes(raw[2:4], "little"),
        "frame_type": chr(raw[4]) if 32 < raw[4] < 127 else raw[4],
        "size": f"{w}x{h}",
        "ris": info.get("ris"), "fsm": info.get("fsm"), "rpur": info.get("rpur"),
        "pixel": pixels, "json_keys": sorted(info)[:25],
        "rooms": len(rooms) if isinstance(rooms, (dict, list)) else None,
    }


def main(root):
    root = Path(root)
    f = root / "9"
    if f.is_file():
        data = json.loads(f.read_text())
        print("Slot 9: curr_id =", data.get("curr_id"), "| Schluessel:", sorted(data))
        for i, e in enumerate(data.get("mapstr") or []):
            keys = sorted(k for k in (e or {}) if k != "map")
            try:
                print(f"  mapstr[{i}] keys={keys}", decode(e["map"]))
            except Exception as exc:
                print(f"  mapstr[{i}] nicht lesbar: {exc}")
    g = root / "9.frame"
    if g.is_file():
        print("9.frame:", decode(g.read_text()))


def archive(path):
    """Archiv-Ordner (/data/map_archive/<did>): pro Slot neuester Stand, Art und Groesse."""
    for slot in sorted(Path(path).iterdir(), key=lambda p: (len(p.name), p.name)):
        files = sorted(slot.glob("*.bin"))
        if not files:
            continue
        raw = files[-1].read_bytes()
        kind = "?"
        try:
            d = json.loads(raw)
            kind = "JSON " + (f"Schluessel {sorted(d)[:6]}" if isinstance(d, dict) else f"Liste[{len(d)}]")
        except Exception:
            try:
                info = decode(raw.decode())
                kind = f"Karten-Frame {info}"
            except Exception:
                kind = f"Binaer/Text, Anfang: {raw[:40]!r}"
        print(f"Slot {slot.name}: {len(files)} Staende, neuester {len(raw)} Byte, {kind}")


if __name__ == "__main__":
    (archive if "map_archive" in sys.argv[1] else main)(sys.argv[1])
