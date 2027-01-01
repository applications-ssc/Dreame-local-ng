# Raumlisten (Kurzbefehle)

Die Web-UI (Seite **Raumlisten**, `/shortcuts`) verwaltet die Kurzbefehle des Roboters: benannte Raumlisten mit Saugstufe, Wasser, Wiederholungen und Modus je Raum. Die Listen liegen auf dem Roboter. Die Tasshack-Integration zeigt sie in Home Assistant als Buttons und im Attribut `shortcuts` des Vacuums; gestartet werden sie mit dem Button oder dem Service `dreame_vacuum.vacuum_start_shortcut` (`shortcut_id` 32 bis 128).

**Stand:** Nutzlasten aus dem MOVA-Plugin (versionCode 1242) und Tasshack gelesen, **am Roboter nicht geprüft**. Reine Funktionen: `dreame_local/app/shortcuts.py`, Tests: `tests/test_shortcuts.py`.

## Protokoll

Aktion `siid 4 / aiid 8`, Eingabe `piid 10` = JSON-String `{"cmd":<Befehl>,"params":{...}}`. Erfolg einer Änderung: `out[0].value == "0"`.

| Befehl | params | Antwort |
| --- | --- | --- |
| `GET_COMMANDS` | `{}` | JSON-Liste `[{"id","name"(Base64),…}]`, gleich der Property `4.48` |
| `GET_COMMAND_BY_ID` | `{"id":n}` | JSON-Liste von Durchgängen, je Durchgang eine Liste von Einträgen |
| `EDIT_COMMAND` | `type 1`: `{id,name(Base64),tasks,mapId,type}` anlegen | `"0"` = Erfolg |
| `EDIT_COMMAND` | `type 2`: `{id,tasks,mapId,type}` Aufgaben ändern | |
| `EDIT_COMMAND` | `type 3`: `{id,name(Base64),type}` umbenennen | |
| `EDIT_COMMAND` | `type 4`: `{id,type}` löschen | |

Start: `START_CUSTOM` (`siid 4 / aiid 1`) mit `piid 1 = 25` (SHORTCUT) und `piid 10` = ID als Text, wie Tasshack `start_shortcut`.

Neue IDs beginnen bei 32 (Plugin `calculateCreateId`); `25` ist der feste Kurzbefehl „Benutzerdefinierte Reinigung“ und wird nicht angefasst.

## Raumeintrag

Für den r9540h (Plugin-Konfiguration `show32WaterLevel = true`): `[raum, saug, wasser, wdh, modus, wisch]`

* `saug`: 0 leise, 1 Standard, 2 stark, 3 Turbo
* `wasser`: Feuchtigkeitswert, Tasshack-Werte 5 / 16 / 27 für niedrig / mittel / hoch
* `wdh`: 1 bis 3
* `modus`: wie `CLEANING_MODE` des Modells (r9540h: 0 Saugen und Wischen, 1 Wischen, 2 Saugen, 3 erst saugen, dann wischen)
* `wisch`: 1 (Plugin-Standard bei 32 Wasserstufen); vorhandene Zusatzwerte bleiben beim Bearbeiten erhalten

Bei Modellen ohne Feuchtigkeitswert gilt als **Annahme** (Tasshack `reload_shortcuts`) `wasser = Stufe + 1`.

## Mehrere Karten

Jeder Kurzbefehl gehört über `mapId` zu einer Karte, seine Raum-IDs gelten nur dort.

* Die Seite zeigt Raumnamen und Name der Karte passend zu dieser `mapId`.
* Bearbeiten behält die `mapId` des Kurzbefehls. Nur wenn er keine nennt, gilt die Karte des Roboters.
* Neue Raumlisten bekommen die gewählte Karte, Vorgabe ist die des Roboters. Duplizieren übernimmt die Karte der Vorlage.
* Vor dem Start wird die Karte des Kurzbefehls ausgewählt (`{"sm":{},"mapid":<id>}`). Der Roboter muss auf ihr stehen.

**Annahme (gelesen, nicht am Roboter geprüft):** `GET_COMMANDS` liefert `mapId` je Eintrag. Fehlt sie, verhält sich alles wie mit nur einer Karte.

## Grenzen

* Kurzbefehle mit Zonen (`-2`), ganzer Wohnung (`-1`) oder mehreren Durchgängen zeigt die Seite an und startet sie, überschreibt sie aber nicht.
* Wenn der Roboter nicht antwortet, zeigt die Seite den letzten gespeicherten Stand (`/data/shortcuts.json`, nur Anzeige).
* Ob der Roboter Kurzbefehle mit dieser lokalen Cloud ausführt und wie viele er erlaubt, ist offen.
