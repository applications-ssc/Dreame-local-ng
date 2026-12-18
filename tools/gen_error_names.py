#!/usr/bin/env python3
"""Erzeugt dreame_local/app/error_names.json aus dem MOVA-Home-RN-Plugin (mova-rn.zip).

Quelle: Funktion getWarnInfos() (Modul projects_dreame.vacuum.common_main_util_WarnInfos)
im index.android.bundle plus die Stringtabellen raw/*_src_resources_string_{de,en}.json.
Die Flags (supportSillAndRamp, isRollerMop, ...) kommen aus config.json des Plugins
mova.vacuum.r9540h. Aufruf:  tools/gen_error_names.py <entpackter rn_plugins-Ordner> <Ausgabe>
"""
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
out = Path(sys.argv[2])
bdir = root / "rn_plugins/mova.vacuum.r9540h/a/mova.vacuum.r9540h"
cfg = json.loads((root / "rn_plugins_res/mova.vacuum.r9540h/a/config.json").read_text("utf8"))
tables = {
    lang: json.loads((bdir / f"raw/projects_dreamevacuumcommon_src_resources_string_{lang}.json").read_text("utf8"))
    for lang in ("de", "en")
}
text = (bdir / "index.android.bundle").read_text("utf8")
start = text.index("function getWarnInfos()")
end = text.index("function getLastWillReason()")
body = text[start:end]

# lokale Variablen der Funktion (bei isRollerMop/supportRollerCover=true, supportFluffyRoll=false)
local = {
    "mopPadStopTitle": "word2581",
    "mopPadStopDesc": "word1742",
    "cleanMopPadDesc": "warn_cleanMopPadDesc",
    "cleanPadStopWorkTitle": "cleanPadStopWork",
    "cleanPadStopWorkInfo": "cleanPadStopWorkTitle",
}


def key_of(expr: str):
    expr = expr.strip().rstrip(",")
    m = re.match(r"_Const\.default\.(\w+) \? (.+?) : (.+)$", expr)
    if m:  # Ternary: Flag aus config.json
        expr = m.group(2) if cfg.get(m.group(1)) else m.group(3)
    m = re.fullmatch(r"_string\.default\.(\w+)", expr.strip())
    if m:
        return m.group(1)
    return local.get(expr.strip())


names = {}
for code, title, desc in re.findall(r"'(\d+)': \{\s*'title': (.*?),\n\s*'desc': (.*?),\n", body):
    tk, dk = key_of(title), key_of(desc)
    if not tk:
        continue
    entry = {}
    for lang, tab in tables.items():
        t = tab.get(tk, "").strip()
        d = tab.get(dk, "").strip() if dk else ""
        if tk == "warn_internalErrorTitle":  # die App haengt "(-Code)" an
            t = f"{t} (-{code})"
        entry[lang] = t
        if d:
            entry[f"desc_{lang}"] = d
    entry["key"] = tk
    names[code] = entry

# Sonderfaelle ausserhalb von warnInfos (Nachrichten-Builder der App)
special = {"68": "removeWaterBoxTitle", "70": "removeMopMessage", "123": "warn_moudlePlumbingTitle2"}
for code, k in special.items():
    names.setdefault(code, {"key": k, **{lang: tables[lang][k].strip() for lang in tables}})
    names[code]["app_hidden"] = bool(cfg.get("mopOrWaterTank")) if code == "68" else False
if "68" in names:  # Hinweistext der App zu Code 68 (Aufgabe fertig, Mopp entfernen)
    for lang in tables:
        names["68"][f"desc_{lang}"] = tables[lang]["removeWaterBoxMessage"].strip()
for code in str(cfg.get("ignoreWarnKeys") or "").split(","):
    if code in names:
        names[code]["app_hidden"] = True

out.write_text(json.dumps(dict(sorted(names.items(), key=lambda kv: int(kv[0]))),
                          ensure_ascii=False, indent=1) + "\n", "utf8")
print(len(names), "Codes ->", out)
