# Aufbau der Web-UI

Kein Build-Schritt: Die Dateien unter `dreame_local/app/webui/` werden so ausgeliefert, wie sie sind.

| Pfad | Inhalt |
| --- | --- |
| `shell.html`, `icons.svg` | Rahmen aller Seiten (Kopf, Navigation, Dialog, Meldungen) und Symbole |
| `pages/<name>.html` | Inhalt einer Seite |
| `static/css/` | `base.css` für alle Seiten, dazu eine Datei je Seite |
| `static/js/<name>.js` | Bedienung einer Seite |
| `static/js/shell.js`, `ui.js` | Kopfzeile und DOM-Bausteine (Dialog, Meldungen, Tabs, Abfragen) |
| `static/js/lib/` | Logik ohne DOM |

`webui.py` setzt Rahmen und Seite beim Start zusammen. Im HTML steht `@@i:name@@` für ein Symbol.

Auf der Serverseite nimmt `web.py` nur Anfragen an. Kartendaten liefert `mapmodel.py`, Befehle an den Roboter baut und sendet `robot_actions.py`.

## Regeln

- **URLs sind relativ** (`static/…`, `api/…`), sonst funktionieren HA-Ingress und Reverse-Proxys nicht.
- **Nur `lib/api.js` spricht mit dem Server.**
- **`lib/` bleibt frei von DOM und Oberfläche.** ESLint meldet Verstöße.
- **`api/state` wird je Seite einmal abgefragt.** Teile der Seite melden sich mit `robot.subscribe()` an; `pollState()` startet die Abfrage. Die Roboterwerte (`props`) kommen nur mit, wenn die Seite `robot.withProps=true` setzt, wie die Diagnose.

- **Der Roboter wird an einer Stelle gewählt.** `shell.js` ruft `useRobot(did)` auf, `lib/api.js` hängt `did` an jede Anfrage. Auch Bild- und Download-URLs kommen deshalb aus `lib/api.js`. Die Auswahl gilt je Tab.

## Mehrere Roboter und Modelle

`fleet.py` hält je Roboter ein `Device`, `web.py` je Roboter Karten, Räume und Raumlisten. Was sich zwischen Modellen unterscheidet (Betriebsarten, Wischfeuchte, CleanGenius), steht als `ModelProfile` in `models.py`. Unbekannte Modelle nutzen die Standardwerte. Neue Profile nur mit Beleg aus einem Mitschnitt oder Log eintragen.

## Späterer Umstieg auf Vue und Pinia

Das ist ein Ausblick, noch nichts davon ist umgesetzt.

| Heute | Später |
| --- | --- |
| `lib/api.js`, `labels.js`, `rooms.js`, `map.js`, `zonedraw.js`, `events.js` | unverändert importieren |
| `lib/state.js` (`data`, `failed`, `refresh()`) | Pinia-Store für den Roboterstatus |
| Zustandsvariablen am Anfang von `js/rooms.js` | Pinia-Store für Karte, Auswahl und Zonen |
| `pages/*.html`, `js/<name>.js`, `ui.js`, `shell.js` | Vue-Komponenten |
| `static/css/` | weiterverwendbar |

- Seiten lassen sich einzeln umstellen, weil jede ihre eigene URL und ihr eigenes Skript hat. Der Karteneditor kommt am besten zuletzt.
- Vite braucht `base: './'`, damit die Pfade hinter Ingress stimmen. `/static/` ist mit `no-cache` und ETag ausgeliefert; das passt auch für einen Vite-Build.
- Karte, Frames und Fahrspur gehören in `shallowRef`, weil tiefe Reaktivität bei tausenden Punkten bremst.
