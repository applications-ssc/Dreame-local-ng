# Karten-Aktionen (Plugin-Protokoll)

Quelle: Geräte-Plugin des MOVA Z60 Ultra Roller (`mova.vacuum.r9540h`), `index.android.bundle`, versionCode 1242, aus der APK-Analyse MOVA Home 1.6.9 (liegt nicht im Repo). Die Nutzlasten wurden **gelesen, nicht am Roboter getestet**.

Alle Edits sind eine Aktion: `siid 6`, `aiid 2`, Eingabe `piid 4` = JSON-String. Antwort: `out` mit `piid 6` (ResultCode), `0` = Erfolg; beim Teilen bedeuten 5, 6 und 15 Fehler.
Reine Funktionen dafür: `dreame_local/app/mapactions.py` (`build_map_payload`, `update_hidden`, `hidden_rooms`, `to_action_params`).

| Aktion | JSON in piid 4 | Umsetzung | Am Roboter geprüft |
| --- | --- | --- | --- |
| Raum aus-/einblenden | `{"delsr":[<Raum-IDs>]}` (ersetzt die bisherige Liste) | Web-UI (Raumliste, Auge-Symbol) | nein, Praxistest steht aus |
| Karte wechseln | `{"sm":{},"mapid":<id>}` | `Device.ensure_saved_map` (schon vorher) | ja (bestehend) |
| Karte speichern | `{"hsm":{},"mapid":<id>}` | nur Nutzlast-Funktion | nein |
| Karte löschen | `{"cm":{},"mapid":<id>}` (ohne ID `{"cm":{}}`) | nur Nutzlast-Funktion, UI folgt mit Bestätigung | nein |
| Karte umbenennen | `{"nrism":{"<mapId>":{"name":"…"}}}` | nur Nutzlast-Funktion | nein |
| Karte drehen | `{"smra":{"<mapId>":{"ra":0\|90\|180\|270}}}` | nur Nutzlast-Funktion | nein |
| Raum benennen (Plugin) | `{"nsr":{"<raumId>":{"type":<Typ>,"index":<n>,"roomID":"…"},…},"mapid":<id>,"autonsr":true}` | nicht umgesetzt | nein |
| Raum benennen (Repo) | `{"nsr":{id:{"name":<base64>,"type":0,"index":0}},"mapid":<id>}` | `web.py` Aktion `rename` | siehe Repo-Historie |
| Bodenart | `{"nsm":{"<raumId>":{"material":<m>,"direction":<d>}},"mapid":<id>}` | nicht umgesetzt | nein |
| Zusammenführen | `{"msr":[id1,id2],"mapid":<id>}` | `web.py` | ja (bestehend) |
| Teilen | `{"dsrid":[x1,y1,x2,y2,<raumId>],"mapid":<id>}` | `web.py` | ja (bestehend) |
| Zonen/Wände | `{"vw":{…}}` | `web.py` | ja (bestehend) |

Mehrere Karten: `siid 6 piid 7` (MultMapState, 1 = aktiv), `piid 8` (MultMapInfo, Liste). Max. 4 gespeicherte Karten (Firmware über `wifiMapVersion`), sonst 3, ohne Multi-Map 1.

## Ausblenden/Einblenden

* Der Schalter im Plugin heißt `supportAreaHiding`.
* Die Liste ersetzt die bisherige. Zum Einblenden wird die ID entfernt und die ganze Restliste gesendet; eine leere Liste blendet alles ein.
* **Annahme:** Die bisherigen IDs stehen als `delsr` auf oberster Ebene im Karten-JSON (`info`). Im Repo und in den Capture-Dateien ist `delsr` bisher nicht belegt. Fehlt das Feld, behandelt die Oberfläche die Liste als leer und sendet beim Ausblenden nur die gewählte ID. Waren auf dem Roboter schon andere Räume ausgeblendet, würden sie dadurch eingeblendet.
* Ob ausgeblendete Räume im Kartenbild des Roboters weiter erscheinen, ist nicht belegt. Die Raumliste markiert sie nur, wenn `delsr` im Karten-JSON steht.

## Offen / nicht belegt

* Aufbau von `vw`/`vws`/`asa` und die Antworten des Roboters.
* Welche der beiden `nsr`-Formen der Roboter bevorzugt (Plugin: `type`/`index`/`roomID`; Repo: Base64-`name`). Nicht ohne Test umstellen.
* Ein Befehl zum Löschen einzelner Räume existiert im Plugin nicht.
