# Individuelle Reinigung, Raumwerte und Bodenarten

Stand: Version 0.11.0. Alle Formate stammen aus der Tasshack-Integration
(`custom_components/dreame_vacuum/dreame/device.py`, `map.py`, `types.py`, `const.py`, Branch `master`)
und dem MOVA-Plugin. **Am Roboter ist nur geprüft, was unten als „geprüft“ steht.**

## Was die Oberfläche tut

* **Schalter „Individuelle Reinigung“** (Übersicht → Reinigungsparameter, erster Wert; Karte & Räume, links vor „Räume reinigen“).
  Schreibt die Property `4.26` (`CUSTOMIZED_CLEANING`) mit 0/1. Tasshack führt sie in `READ_WRITE_PROPERTIES` (types.py).
  * Aus: Übersicht bedienbar, Raumwerte in der Raumliste ausgegraut.
  * Ein: Raumwerte bedienbar, die globalen Parameter in der Übersicht ausgegraut.
* **Raumwerte** (Wiederholungen 1 bis 3, Modus, Saugkraft 0 bis 3, Feuchtigkeit 1 bis 32, jeweils als Zahl):
  Änderung sendet `{"customeClean":[[Raum,Saug,Feuchte,Wdh,Modus,Wischeinst.],…]}` über `siid 6 / aiid 2 / piid 4`
  (Tasshack `set_cleanset` → `update_map_data_async`). Es gehen immer alle Räume mit; Grundlage sind die
  Werte aus dem letzten Frame-`cleanset`. Ohne diese Werte wird nichts gesendet (kein Raten).
  * Saugkraft 0 Leise, 1 Standard, 2 Max, 3 Turbo (Tasshack prüft 0 bis 3).
  * Feuchtigkeit 1 bis 32 (Tasshack `wetness_level`); Tasshack-Stufen 5 (fast trocken), 16 (feucht), 27 (nass).
  * Modus je Raum: 0 Saugen, 1 Wischen, 2 Wischen und Saugen (`roomattrs.MODE`, nicht die globale Tabelle).
  * Wird die Feuchtigkeit geändert und der Raum hat eine Wischeinstellung (Position 5), werden deren Wasser- und
    Effekt-Halbbyte auf 0 gesetzt, die Route bleibt (Tasshack `set_segment_wetness_level`).
  * Nicht änderbar während einer Reinigung (Tasshack lehnt das ebenfalls ab).
* **Feuchtigkeit in der Übersicht**: Schieber 1 bis 32 → `WETNESS_LEVEL` (28.1), dazu `WATER_VOLUME` (1/2/3)
  nach den Tasshack-Schwellen. Bänder: 1–5 fast trocken (Auswahlwert 5), 6–26 feucht (16), 27–32 nass (27).
  Die HA-Entität bleibt bei den drei Stufen (`water` unverändert).
* **Bodenarten**: Kein Material (0), Holz horizontal/vertikal (1), Fliese (2), Mittel- bis Hochflorteppich (5),
  Kurzflorteppich (6), Teppich (7). Holz und Fliese senden unverändert `{"nsm":{"<id>":{"material":m,"direction":d}},"mapid":…}`
  (**geprüft** am r9540h, siehe `MAP-ACTIONS.md`).

## Noch nicht am Roboter geprüft

| Funktion | Beleg | Offen |
| --- | --- | --- |
| Schalter schreibt 4.26 | Tasshack types.py (Property und `READ_WRITE_PROPERTIES`) | Ob der r9540h den Wert so annimmt |
| Raumwerte `customeClean` | Tasshack `set_cleanset`, `editor.cleanset` | Feldzahl am r9540h (Plugin: keine Wischtemperatur) |
| Kein Material (`{"material":0}`) | Tasshack `floor_material` | Wirkung am r9540h |
| Teppichtypen | Tasshack `set_segment_floor_material` (nsm-Material 7 bzw. 6 plus `carpetmaterial.roomcpt`) | Ob der r9540h Teppichtypen kennt; Tasshack sendet `nsm` für alle Räume, hier nur für den einen |
| Route (Standard/Schnell) | nur global in HA | nicht umgesetzt |

Warnung aus `MAP-ACTIONS.md`: Nach `nsm` setzen manche Modelle Raumnamen zurück (Tasshack-Issue 1877). Namen vorher notieren.

## Anleitung: Werte aus Home Assistant mitschneiden

Damit lassen sich die offenen Punkte belegen, ohne etwas zu raten. Der Cloud-Ersatz protokolliert jeden an den
Roboter gesendeten Befehl mit Parametern (Diagnose-Seite, Ereignisse; Typ `command`, auf 500 Zeichen gekürzt).

1. Cloud-Ersatz mit `LOG_LEVEL=debug` starten, Roboter online, Karte geladen. Raumnamen und aktuelle Bodenarten notieren.
2. In Home Assistant **einen Schritt nach dem anderen** ausführen, nach jedem Schritt 10 Sekunden warten und den
   Zeitpunkt notieren:
   1. Schalter „Individuelle Reinigung“ ein, dann aus.
   2. Bei einem Raum Saugkraft ändern, danach Feuchtigkeit (Selection „Wischpad-Feuchtigkeit“, dann Numerisch), Wiederholungen, Modus.
   3. Bei einem Raum nacheinander Bodenmaterial „Kein Material“, „Mittel- bis Hochflorteppich“, „Kurzflorteppich“, „Teppich“, zuletzt wieder „Holzboden“/„Bodenfliese“.
3. In der Diagnose-Seite die Ereignisse `command` zu diesen Zeitpunkten kopieren (Raum-IDs dürfen stehenbleiben,
   Roboter-IP, Tokens und Zugangsdaten nicht). Alternativ `docker logs <container> | grep -- '->'`.
4. Gleiche Schritte danach in der Weboberfläche ausführen und die Nutzlast vergleichen (`dry_run` auf
   `api/rooms/action` zeigt sie, ohne zu senden).
5. Für Aussagen zum Protokoll zusätzlich einen Frame nach dem Schritt anfordern (Karte anfordern) und den
   `cleanset`-Eintrag des Raums mitliefern.

Tests: `tests/test_custom_cleaning.py`.
