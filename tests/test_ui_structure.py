"""Strukturregeln der Web-UI (ohne aiohttp, wie test_ui_selects per Quelltext gelesen)."""
import re
import unittest

from ui_source import SCRIPTS, SRC, read
import webui

# ids, auf die Bedienung, Tests und Doku zugreifen: duerfen beim Umbau nicht verschwinden
HOME_IDS = ["suction", "water", "mode"]
DIAG_IDS = ["refresh", "mapreq", "mapcheck", "log", "propBody", "rawToggle", "evCount", "dEvents", "dClients", "dUploads"]
HOME_CMDS = ["start", "pause", "stop", "return_to_base", "locate"]
ROOMS_IDS = ["mapimg", "overlay", "roomlist", "merge", "clean", "reload", "request",
             "backup", "fastmap", "zoneSave", "zoneClean", "zoneClear"]


class UiStructureTests(unittest.TestCase):
    def test_imports_match_exports(self):
        # Ohne Build-Schritt faellt ein falscher Name sonst erst im Browser auf.
        exports = {p: set(re.findall(r"^export (?:async )?(?:const|let|function) ([\w$]+)", p.read_text(encoding="utf-8"), re.M))
                   for p in SCRIPTS}
        for path in SCRIPTS:
            for names, ref in re.findall(r"^import {([^}]+)} from '([^']+)';", path.read_text(encoding="utf-8"), re.M):
                target = (path.parent / ref).resolve()
                self.assertIn(target, exports, (path.name, ref))
                self.assertEqual({n.strip() for n in names.split(",")} - exports[target], set(), (path.name, ref))

    def test_server_access_only_through_api_module(self):
        users = [p.name for p in SCRIPTS if re.search(r"\bfetch\(|['\"`]api/", p.read_text(encoding="utf-8"))]
        self.assertEqual(users, ["api.js"])

    def test_dark_values_are_the_same_in_both_rules(self):
        # Einmal fuer das Betriebssystem, einmal fuer die eigene Wahl.
        blocks = re.findall(r"(?::root:not\(\[data-theme=light\]\)|:root\[data-theme=dark\])\{([^}]+)\}", read("static/css/base.css"))
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[0], blocks[1])

    def test_conn_indicator_single_source(self):
        # Der Online-Indikator haengt nur am gemeinsamen Status in shell.js, nicht an Seiten-Skripten;
        # jede Seite startet dafuer genau eine Statusabfrage (sonst bliebe "Verbinde ..." stehen).
        calls = re.findall(r"\bsetConn\(", SRC)
        self.assertEqual(len(calls), 2)  # Definition und Anmeldung
        self.assertEqual(len(re.findall(r"\bsetConn\(", read("static/js/shell.js"))), 2)
        for page in webui.PAGES:
            self.assertEqual(read(f"static/js/{page}.js").count("pollState("), 1, page)

    def test_no_external_resources(self):
        # Keine CDN-Schriften/-Skripte: nur data:-, relative und Namespace-URLs.
        urls = re.findall(r"""(?:src|href)=["'](https?:[^"']+)""", SRC)
        urls += re.findall(r"@import\s+url\(\s*['\"]?(https?:[^)'\"]+)", SRC)
        self.assertEqual(urls, [])

    def test_urls_are_relative(self):
        # Reverse-Proxy/Ingress: fetch('api/...') statt fetch('/api/...'), keine absoluten Seitenlinks.
        self.assertEqual(re.findall(r"""(?:request|fresh|send|fetch)\(\s*['"`]/""", SRC), [])
        self.assertEqual(re.findall(r"""(?:href|src|action)=["']/(?!/)""", SRC), [])
        for endpoint in ("api/state", "api/diagnostics", "api/mapcheck", "api/command", "api/rooms", "api/rooms/action", "api/map.png"):
            self.assertIn(f"'{endpoint}", SRC)

    def test_required_controls_exist(self):
        for ident in HOME_IDS + ROOMS_IDS + DIAG_IDS:
            self.assertRegex(SRC, rf'id="{ident}"', ident)
        for cmd in HOME_CMDS:
            self.assertIn(f'data-cmd="{cmd}"', SRC)
        for zone in ("nogo", "nomop", "wall", "clean"):
            self.assertIn(f'data-zone="{zone}"', SRC)

    def test_rename_per_room_split_in_actionbar(self):
        # Umbenennen sitzt in jeder Zeile der Raumliste; Teilen steht vor Zusammenfuehren in der Aktionsleiste.
        self.assertIn("act('rename','edit','umbenennen')", SRC)
        self.assertNotIn("act('split'", SRC)
        self.assertNotIn('id="rename"', SRC)
        self.assertLess(SRC.index('id="split"'), SRC.index('id="merge"'))
        self.assertLess(SRC.index('id="clean"'), SRC.index('id="split"'))

    def test_selects_have_visible_labels(self):
        for select in ("suction", "water", "mode"):
            self.assertRegex(SRC, rf'<label for="{select}">')

    def test_mode_select_is_rebuilt_from_mode_options(self):
        self.assertIn("s.mode_options", SRC)
        self.assertIn("modeSel.dataset.opts", SRC)

    def test_map_image_reloaded_only_on_version_change(self):
        self.assertRegex(SRC, r"if\(ver!==mapVer\)\{mapVer=ver;[^}]*img\.src=")
        # nur im Karten-Skript zaehlen; die Sicherungsseite hat eine eigene Vorschau mit img.src
        self.assertEqual(read("static/js/rooms.js").count("img.src="), 1)

    def test_destructive_actions_use_confirmation_dialog(self):
        for call in ("title:'Räume zusammenführen?'", "title:'Raum teilen?'", "title:'Zonen an den Roboter senden?'",
                     "title:'Alle Zonen löschen?'"):
            self.assertIn(call, SRC)
        self.assertNotRegex(SRC, r"\bconfirm\(|\bprompt\(|\balert\(")

    def test_reduced_motion_respected(self):
        self.assertIn("prefers-reduced-motion:reduce", SRC)

    def test_dark_and_light_themes(self):
        self.assertIn("prefers-color-scheme:dark", SRC)
        self.assertIn("[data-theme=dark]", SRC)
        self.assertIn("[data-theme=light]", SRC)

    def test_map_zoom_gestures(self):
        self.assertIn("viewport.addEventListener('wheel'", SRC)  # Strg/Cmd + Rad, Trackpad-Pinch
        self.assertIn("{passive:false}", SRC)
        self.assertIn("addEventListener('pointerdown'", SRC)  # Touch: Pinch und Ziehen
        self.assertIn("touch-action:none", SRC)
        self.assertIn("ZMAX", SRC)
        self.assertIn("function doubleTap", SRC)  # Doppeltippen: zurueck auf 1x
        self.assertIn("function pageScroll", SRC)  # ein Finger scrollt die Seite

    def test_diagnostics_page(self):
        # Diagnose & Ereignisse liegt auf eigener Seite mit Navigation, Kopfbereich und drei Tabs.
        self.assertIn('href="diagnostics"', SRC)
        self.assertNotIn('id="diagBox"', SRC)
        tabs = re.findall(r'role="tab" id="t-(\w+)"', SRC)
        self.assertEqual([t for t in tabs if t in ("props", "events", "uploads")], ["props", "events", "uploads"])
        self.assertEqual(re.findall(r'<select id="evCount">(.*?)</select>', SRC, re.S)[0].count("<option>"), 4)
        for n in (25, 50, 100, 250):
            self.assertIn(f"<option>{n}</option>", SRC)
        self.assertIn('role="switch" id="rawToggle"', SRC)
        self.assertIn("Datum &amp; Uhrzeit", SRC)


if __name__ == "__main__":
    unittest.main()
