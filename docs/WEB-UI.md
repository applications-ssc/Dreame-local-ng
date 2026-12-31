# Aufbau der Web-UI

Die Oberfläche ist eine Vue-Anwendung (Vue 3, Pinia, vue-router, vue-i18n, TypeScript) unter `dreame_local/frontend/`. Vite baut sie nach `dreame_local/app/webui/`, dieser Ordner liegt nicht im Repository. Im Container erledigt das die erste Stufe des Docker-Builds.

## Entwickeln

```bash
cd dreame_local/frontend
npm ci
npm run dev        # Vite-Server mit sofortiger Aktualisierung
npm run build      # Typen prüfen und bauen, danach zeigt auch das Backend die neue Oberfläche
npm run lint
npm test
```

`npm run dev` leitet `/api` an `http://localhost:8099` weiter. Ein anderes Backend nennt `DREAME_BACKEND`, zum Beispiel `DREAME_BACKEND=http://<add-on-host>:8099 npm run dev`. Befehle gehen dann an den echten Roboter.

## Ordner

| Pfad in `frontend/src/` | Inhalt |
| --- | --- |
| `views/` | eine Komponente je Seite |
| `components/base/` | Bausteine ohne Bezug zum Roboter (Knopf, Auswahl, Karte, sortierbare Liste, Tabs) |
| `components/json/` | Anzeige von JSON, formatiert mit einklappbaren Objekten und Arrays oder unformatiert |
| `components/<bereich>/` | Teile einer Seite |
| `stores/` | Pinia: Roboterstatus, Karte, Karteneditor, Raumlisten, Sicherungen, Diagnose, Einstellungen, Meldungen und Dialoge |
| `composables/` | wiederverwendete Abläufe, zum Beispiel Abfragen, Zeichnen und Zoomen auf der Karte |
| `lib/` | Logik ohne Vue und ohne DOM |
| `api/` | Zugriff auf den Server und Typen der Antworten |
| `locales/` | alle Texte, eine Datei je Sprache |

Auf der Serverseite nimmt `web.py` nur Anfragen an. Kartendaten liefert `mapmodel.py`, Befehle an den Roboter baut und sendet `robot_actions.py`. `webui.py` kennt den Ordner der gebauten Oberfläche und die Adressen ihrer Seiten.

## Regeln

- **URLs sind relativ** (`base: './'`, `api/…`), sonst funktionieren HA-Ingress und Reverse-Proxys nicht. Eine neue Seite braucht einen Eintrag im Router und in `webui.PATHS`.
- **Nur `api/` spricht mit dem Server.** Dort hängt auch der gewählte Roboter (`did`) an jeder Adresse, auch an Bild- und Download-URLs. Die Auswahl gilt je Browser-Tab.
- **Pinia ist die einzige Quelle für gemeinsamen Zustand.** Komponenten halten nur, was sie allein betrifft, etwa einen Eingabeentwurf.
- **Nur der Roboter-Store fragt `api/state` ab.** Die Roboterwerte (`props`) kommen nur mit, wenn `withProps` gesetzt ist, wie in der Diagnose.
- **Karte und Fahrspur liegen in `shallowRef`,** weil tiefe Reaktivität bei tausenden Punkten bremst.
- **`lib/` bleibt frei von DOM und Vue.** ESLint meldet Verstöße.
- **Kein fester Text in Komponenten.** ESLint meldet auch das.

## Texte und Sprachen

Beim ersten Aufruf gilt die Sprache des Browsers, danach die Auswahl in der Kopfzeile. Ohne passende Sprache erscheint Englisch.

Eine weitere Sprache braucht eine Datei unter `locales/` und einen Eintrag in `LOCALES` (`i18n/index.ts`). Fehlende Schlüssel meldet `vue-tsc`.

Fehler liefert der Server mit einem Code (`problem.py`), den Werten dazu und einem deutschen Text. Die Oberfläche übersetzt den Code im Abschnitt `error`. Der Text des Servers erscheint nur, wenn der Code dort fehlt.

## Mehrere Roboter und Modelle

`fleet.py` hält je Roboter ein `Device`, `web.py` je Roboter Karten, Räume und Raumlisten. Was sich zwischen Modellen unterscheidet (Betriebsarten, Wischfeuchte, CleanGenius), steht als `ModelProfile` in `models.py`. Unbekannte Modelle nutzen die Standardwerte. Neue Profile nur mit Beleg aus einem Mitschnitt oder Log eintragen.
