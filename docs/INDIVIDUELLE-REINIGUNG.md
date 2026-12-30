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
  Werte aus dem letzten Frame-`cleanset`. Bestätigte Änderungen, die dieser Frame noch nicht enthält, rechnet
  die App ein (`/data/cleanset_edits.json`), damit eine zweite Änderung die erste nicht zurücksetzt. Ohne diese Werte wird nichts gesendet (kein Raten).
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
  (am r9540h geprüft, siehe `MAP-ACTIONS.md`; Kein Material und Teppichtypen am HA-Trace belegt).

## Am HA-Trace belegt (Version 0.11.0)

Der Nutzer hat die Befehle der HA-Integration an den r9540h mitgeschnitten. Übereinstimmung mit den Formaten dieser Oberfläche:

| Funktion | Trace | Stand |
| --- | --- | --- |
| Schalter | `set_properties` `siid 4 / piid 26`, Wert 1/0 | identisch |
| Raumwerte | `{"customeClean":[[Raum,Saug,Feuchte,Wdh,Modus,Wischeinst.],…]}` mit allen Räumen, Reihenfolge wie im Frame (nicht nach ID) | identisch |
| Saugkraft | 0 Leise, 1 Standard, 2 Max, 3 Turbo | identisch |
| Feuchtigkeit | Wert 1 bis 32 an Position 2; die Wischeinstellung 546 wird dabei zu 2 (Wasser- und Effekt-Halbbyte 0) | identisch |
| Modus je Raum | 0 Saugen, 1 Wischen, 2 Saugen und Wischen | identisch |
| Route je Raum | nur im Modus Wischen; unterstes Halbbyte der Wischeinstellung: 1 Standard, 2 Intensiv (Standardwert), 3 Tief; oberstes Halbbyte wird 0 (546 → 34) | umgesetzt (neu) |
| Kein Material | `{"nsm":{"<id>":{"material":0}},"mapid":…}` | identisch |
| Teppichtypen | Mittel/Hoch: `material 7` + `carpetmaterial.roomcpt [[id,5]]`; Kurzflor: `material 7` + `[[id,6]]`; Teppich (von Kurzflor): `material 6` + `[[id,7]]` | identisch, nur der eine Raum (HA sendet ebenfalls nur einen) |
| Holz / Fliese | Holz `{"material":1,"direction":0}`, Fliese `{"material":2}` ohne Richtung | wie bisher (Fliese hier mit `direction`, am Roboter geprüft) |

* **CleanGenius:** Ist CleanGenius an (Routine oder gründlich), ist „Individuelle Reinigung“ in HA nicht verfügbar
  (Tasshack: `customized_cleaning` gilt dann nicht). Die Oberfläche sperrt den Schalter dann ebenfalls und lehnt das Setzen ab.
* **Raumnummer:** Die Nummer in HA entspricht nicht der Raum-ID (alphabetische Sortierung); gesendet werden immer Raum-IDs.
* **Raumreihenfolge:** `{"cleanareaorder":[{"<id>":1},{"<id>":2},…]}` über `siid 6 / aiid 2 / piid 4`, alle Räume der
  bisherigen Reihenfolge, Positionen ab 1 (Trace: zweimal Position 16 → 17, die folgenden Räume rücken nach). In der
  Raumliste unter „Karte & Räume“ per Ziehen am Griff (⠿) oder mit den Pfeiltasten ↑ ↓ änderbar, nur bei Sortierung
  „Reinigungsreihenfolge“ aufsteigend. Gesendet wird immer die komplette Liste; Räume ohne Position in `cleanareaorder`
  lassen sich nicht ziehen. Die Position aus `cleanareaorder` hat jetzt Vorrang vor dem Sortierwert aus dem Frame-`cleanset`.
  Schnell (Route 4) bleibt nur global.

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
