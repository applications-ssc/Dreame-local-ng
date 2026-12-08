#!/usr/bin/env python3
"""Karten-Inventar eines Upload-Verzeichnisses (Slots 9 und 9.frame).

Aufruf: python3 tools/map_inventory.py /data/uploads/ali_dreame/<uid>/<did>
        python3 tools/map_inventory.py /data/map_archive/<did>
        python3 tools/map_inventory.py --keys <Datei>   [cleanset,rism,...] (alle JSON-Schluessel; Werte der genannten Schluessel voll, rism rekursiv)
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
        "pixel": pixels, "json_keys": sorted(info),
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


def describe_value(v, depth=0):
    """Kurzbeschreibung eines JSON-Werts: Typ, Laenge, kleine Werte im Klartext."""
    if isinstance(v, dict):
        inner = ", ".join(f"{k}: {describe_value(x, depth + 1)}" for k, x in list(v.items())[:12]) if depth < 2 else "..."
        return f"dict[{len(v)}]{{{inner}}}"
    if isinstance(v, list):
        return f"list[{len(v)}]" + (f" z.B. {describe_value(v[0], depth + 1)}" if v and depth < 2 else "")
    if isinstance(v, str):
        return f"str[{len(v)}]" if len(v) > 40 else repr(v)
    return repr(v)


def sniff(raw):
    """Unbekannte Binaerdaten beschreiben: Magic, Archiv-Inhalt, Textanfang."""
    import io, tarfile, zipfile
    print("  Groesse:", len(raw), "Byte; Anfang (hex):", raw[:32].hex(" "))
    print("  Anfang (Text):", repr(raw[:80]))
    if raw[:4] == b"PK\x03\x04":
        z = zipfile.ZipFile(io.BytesIO(raw))
        for i in z.infolist()[:40]:
            print("  zip:", i.filename, i.file_size)
        return
    try:
        t = tarfile.open(fileobj=io.BytesIO(raw))
        for m in t.getmembers()[:40]:
            print("  tar:", m.name, m.size)
        return
    except Exception:
        pass
    if raw[:16] == b"SQLite format 3\x00":
        print("  SQLite-Datenbank")
    elif raw[:2] == b"\x1f\x8b":
        print("  gzip")
    elif raw[:3] == b"BZh":
        print("  bzip2 (verschachtelt)")


def keys(path, show=()):
    """Alle JSON-Schluessel einer Karten-Datei (Slot 9, 9.frame, Archiv *.bin) mit Werte-Kurzform.

    bzip2- und gzip-Daten (Slots 100 bis 102) werden entpackt; ist der Inhalt kein
    JSON oder Karten-Frame, wird er mit sniff() beschrieben.
    """
    raw = Path(path).read_bytes()
    import bz2, gzip
    for _ in range(3):
        try:
            if raw[:3] == b"BZh":
                raw = bz2.decompress(raw)
            elif raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            else:
                break
            print("entpackt:", len(raw), "Byte")
        except Exception as exc:
            print("Entpacken fehlgeschlagen:", exc)
            break
    try:
        data = json.loads(raw)
        print("JSON:", describe_value(data))
        for e in (data.get("mapstr") or []) if isinstance(data, dict) else []:
            blob = e.get("map")
            if blob:
                print("  mapstr-Eintrag:", {k: v for k, v in e.items() if k != "map"})
                keys_of_frame(blob, show)
        return
    except Exception:
        pass
    try:
        keys_of_frame(raw.decode(), show)
    except Exception:
        sniff(raw)


def keys_of_frame(blob, show=(), indent="  "):
    t = blob.strip().replace("_", "/").replace("-", "+")
    raw = zlib.decompress(base64.b64decode(t + "=" * (-len(t) % 4)))
    w = int.from_bytes(raw[19:21], "little")
    h = int.from_bytes(raw[21:23], "little")
    info = json.loads(raw[27 + w * h:].decode("utf8"))
    print(f"{indent}Karten-Frame {w}x{h}, map_id {int.from_bytes(raw[0:2], 'little')}, JSON-Schluessel ({len(info)}):")
    for k in sorted(info):
        print(f"{indent}  {k}: {describe_value(info[k])}")
    for k in show:
        if k in info and k != "rism":
            print(f"{indent}VOLL {k}: {json.dumps(info[k], ensure_ascii=False)[:3000]}")
    rism = info.get("rism")
    if "rism" in show and isinstance(rism, str):
        print(f"{indent}rism (eingebettete gespeicherte Karte):")
        try:
            keys_of_frame(rism, show, indent + "    ")
        except Exception as exc:
            print(f"{indent}  rism nicht lesbar: {exc}")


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
    arg = sys.argv[1]
    if len(sys.argv) > 2 and sys.argv[1] == "--keys":
        keys(sys.argv[2], tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else ())
    else:
        (archive if "map_archive" in arg else main)(arg)
