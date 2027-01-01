---
name: Dreame Local NG
description: Ruhige, kompakte Bedienoberfläche zur Steuerung und Wartung lokaler Saugroboter.
colors:
  paper: "#f3f1ec"
  surface: "#ffffff"
  surface-sunken: "#ebe8e1"
  line: "#d9d5ca"
  line-strong: "#7d786c"
  ink: "#1d2125"
  muted: "#565b61"
  petrol: "#0b5f73"
  petrol-deep: "#094d5f"
  petrol-soft: "#d6eaf0"
  ok: "#1b6e3c"
  warn: "#7a4f00"
  warn-soft: "#f6e8c8"
  danger: "#b3261e"
  danger-soft: "#f7dcd9"
  map-ground: "#e4e1d9"
  zone-no-go: "#c0182b"
  zone-no-mop: "#1f4eb4"
  zone-clean: "#0f7a35"
  night: "#14181c"
  night-surface: "#1c2127"
  night-surface-sunken: "#262c33"
  night-line: "#333b44"
  night-line-strong: "#78838e"
  night-ink: "#eceff2"
  night-muted: "#a4adb6"
  night-petrol: "#5cc4dc"
  night-petrol-soft: "#1d3b44"
  night-petrol-ink: "#8fdcee"
  night-on-petrol: "#06242c"
typography:
  display:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  title:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 650
    lineHeight: 1.45
  panel-title:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 650
    lineHeight: 1.45
  body:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.2
  hint:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.45
  data:
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "0.8125rem"
    lineHeight: 1.45
rounded:
  sm: "8px"
  md: "12px"
  dialog: "16px"
  pill: "999px"
spacing:
  xs: "0.25rem"
  sm: "0.5rem"
  md: "0.75rem"
  lg: "1rem"
  xl: "1.25rem"
components:
  button-default:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "0.45rem 0.95rem"
    height: "2.5rem"
  button-compact:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0.25rem 0.65rem"
    height: "2.125rem"
  button-primary:
    backgroundColor: "{colors.petrol}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    padding: "0.45rem 0.95rem"
    height: "2.5rem"
  button-primary-hover:
    backgroundColor: "{colors.petrol-deep}"
  button-danger:
    backgroundColor: "{colors.danger}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    height: "2.5rem"
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "1rem 1.1rem"
  field:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0.45rem 0.75rem"
    height: "2.5rem"
  tab-selected:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    height: "2.5rem"
  nav-current:
    backgroundColor: "{colors.petrol-soft}"
    textColor: "{colors.petrol}"
    rounded: "{rounded.pill}"
    height: "2.5rem"
  room-row-selected:
    backgroundColor: "{colors.petrol-soft}"
    textColor: "{colors.petrol}"
    rounded: "{rounded.sm}"
    height: "2.75rem"
  toast:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.md}"
  status-pill:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "0.3rem 0.75rem"
---

# Design System: Dreame Local NG

## Overview

**Creative North Star: "Das Werkstatt-Pult"**

Die Oberfläche ist ein ruhiges Pult, an dem man den Roboter steuert und wartet. Alles Nötige liegt in Reichweite, nichts drängt sich vor. Warmes Papiergrau trägt weiße Karten, Petrol zeigt, was ausgewählt und was zu tun ist. Wo es um Karte, Diagnose und Sicherungen geht, kommt etwas vom Kontrollbuch dazu: präzise, mit echten Werten, aber verständlich beschriftet.

Die Dichte ist kompakt, ohne überladen zu wirken. Auf einen Bildschirm gehören Zustand, Karte und Aktionen, nicht Erklärungen dazu. Ein Hinweistext steht nur, wo eine Funktion nicht offensichtlich ist oder sich ähnliche Aktionen unterscheiden. Vorbild sind die kurzen Sätze unter den Aktionen in „Karte & Räume“, Bereich „Karte“.

**Key Characteristics:**
- Warmes Papiergrau als Grund, weiße Karten mit feiner Linie.
- Ein Akzent: Petrol für Handlung, Auswahl, Karte und laufende Vorgänge.
- Flach im Ruhezustand, Schatten nur für Schwebendes und das gewählte Tab.
- Kompakt am Mauszeiger, größere Zielflächen bei Touch.
- Hell und dunkel gleichwertig, nach Systemeinstellung oder eigener Wahl.

## Colors

Warme, zurückhaltende Neutraltöne mit einem kühlen Akzent. Die kräftigsten Farben gehören der Karte. Im Dunkelmodus wird Petrol zu hellem Türkis mit dunkler Schrift darauf.

### Primary
- **Werkstatt-Petrol** (#0b5f73): Hauptaktion, eingeschalteter Schalter, Fokusring, Griffpunkte und bearbeitete Zone auf der Karte. Beim Überfahren Tiefes Petrol (#094d5f). Dunkel: Helles Türkis (#5cc4dc).
- **Petrol-Schleier** (#d6eaf0): Aktuelle Seite, gedrückter Umschalter, ausgewählter Raum, laufende Anfrage an der Karte.

### Secondary
- **Sperrzonen-Rot** (#c0182b): Sperrzone, schraffiert.
- **Wischverbot-Blau** (#1f4eb4): Wisch-Verbot, gestrichelter Rand.
- **Reinigungszonen-Grün** (#0f7a35): Reinigungszone und zugehörige Marker.

Diese drei Farben gelten nur auf der Karte und in ihren Legenden.

### Tertiary
- **Betriebsgrün** (#1b6e3c): Reinigt, in der Station, online, Akku.
- **Bernstein** (#7a4f00 auf #f6e8c8): Warnung, Pause, Rückkehr.
- **Warnrot** (#b3261e auf #f7dcd9): Fehler, niedriger Akku, unwiderrufliche Aktion.

### Neutral
- **Papiergrau** (#f3f1ec): Seitengrund.
- **Weiß** (#ffffff): Karten, Felder, Knöpfe.
- **Vertieftes Grau** (#ebe8e1): Hover, Tab-Leiste, deaktivierte Hauptaktion.
- **Haarlinie** (#d9d5ca): Kartenränder und Trenner.
- **Kräftige Linie** (#7d786c): Ränder bedienbarer Elemente.
- **Tinte** (#1d2125) und **Gedämpfte Tinte** (#565b61): Text und Nebentext.
- **Kartengrund** (#e4e1d9): Fläche hinter der Karte.
- **Nachtgrund** (#14181c) und **Nachtfläche** (#1c2127): Dunkelmodus, die übrigen Nachttöne stehen im Kopf dieser Datei.

Die acht Raumfarben kommen vom Server (`mapmodel.py`, `mapview.py`) und sind in Karte und Raumliste gleich.

### Named Rules
**The Working Accent Rule.** Petrol ist der einzige Akzent und trägt immer Bedeutung. Auf der Karte und im Status darf er mehr Raum einnehmen als heute, etwa für Auswahl, Bearbeitung und laufende Vorgänge. Als reine Verzierung kommt er nicht vor.

**The Signal Keeps Its Color Rule.** Grün, Bernstein und Rot melden Zustände und werden nicht durch Petrol ersetzt. Ein Text oder Symbol sagt dasselbe noch einmal.

## Typography

**Display Font:** Systemschrift (ui-sans-serif, system-ui)
**Body Font:** Systemschrift
**Label/Mono Font:** ui-monospace (mit SFMono-Regular, Menlo, Consolas)

**Character:** Sachlich und vertraut. Die Hierarchie entsteht durch Gewicht und kleine Größenschritte. Ziffern sind gleich breit, damit Werte in Listen fluchten.

### Hierarchy
- **Display** (700, 1.75rem, 1.15): Nur der aktuelle Roboterzustand auf der Übersicht.
- **Title** (650, 1.125rem): Seiten- und Dialogtitel.
- **Panel-Title** (650, 0.9375rem): Überschriften von Karten und Bereichen.
- **Body** (400, 1rem, 1.45): Text und Felder.
- **Label** (600, 0.9375rem, 1.2): Knöpfe, Navigation, Schalter. Tabs mit 650.
- **Hint** (400, 0.875rem, gedämpft): Kurze Hinweise. Kleinste Beschriftungen wie Chips und Pillen haben 0.8125rem.
- **Data** (Mono, 0.8125rem): Rohwerte in Diagnose und JSON.

### Named Rules
**The Short Hint Rule.** Ein Hinweis ist ein Satz, höchstens zwei, und nennt die Folge oder den Unterschied. Beispiel: „Der Roboter fährt los und erstellt die Karte neu.“ Was die Beschriftung schon sagt, bekommt keinen Hinweis.

## Layout

Zwei Seitenformen. Normale Seiten sind eine mittige Spalte bis 62rem. „Karte & Räume“ füllt ab 60rem das Fenster: links die Karte, rechts eine 30rem breite Spalte, in der nur der Bereich selbst scrollt. Darunter klebt die Karte oben (36 % der Fensterhöhe, mindestens 13rem) und die Bedienung scrollt darunter weg. In flachem Querformat klebt sie nicht.

Die Navigation steht unter Name und Status, ab 94rem in derselben Zeile, sofern keine Roboterauswahl da ist. Bei 30, 34 und 40rem rücken einzelne Bauteile enger zusammen.

Der häufigste Abstand ist 0.5rem, zwischen Karten 1rem, zwischen Karte und Seitenspalte 1.25rem. Bedienelemente sind 2.5rem hoch, kompakte 2.125rem. Bei Touch wachsen Knöpfe, Felder, Tabs und Navigation auf 2.75rem.

## Elevation & Depth

Flächen liegen flach. Tiefe entsteht durch Papiergrau, Weiß und Vertieftes Grau sowie feine Linien. Schatten bekommt nur, was über der Seite schwebt oder gerade gewählt ist.

### Shadow Vocabulary
- **Abgehoben** (`box-shadow: 0 1px 2px rgb(20 24 28/.06), 0 6px 18px rgb(20 24 28/.08)`): Gewähltes Tab und Meldungen. Im Dunkelmodus kräftiger.
- **Gegriffen** (`box-shadow: 0 4px 14px rgb(0 0 0 / 0.3)`): Listeneintrag beim Ziehen.
- **Dialog** (`box-shadow: 0 24px 64px rgb(0 0 0 / 0.35)`): Dialog über abgedunkelter Seite.

### Named Rules
**The Flat-By-Default Rule.** Karten ruhen ohne Schatten. Ein Schatten heißt: gewählt, gegriffen oder über der Seite.

## Shapes

Sanft gerundet, mit klarer Abstufung: Felder, Knöpfe und Listenzeilen 8px, Karten, Kartenansicht und Meldungen 12px, Dialoge 16px. Navigation, Tabs, Chips und Statusanzeigen sind volle Pillen. Ränder sind 1px: Haarlinie für ruhende Flächen, kräftige Linie für Bedienbares.

Auf der Karte unterscheidet die Form mit: Sperrzone schraffiert, Wisch-Verbot gestrichelt, Reinigungszone gefüllt, virtuelle Wand als dunkle Linie.

## Components

Kompakt und griffig: klare Zustände, kurze Beschriftungen, nichts Überflüssiges.

### Buttons
- **Shape:** Sanft gerundet (8px), 2.5rem hoch, kompakt 2.125rem.
- **Primary:** Petrol mit weißer Schrift, Innenabstand 0.45rem 0.95rem.
- **Hover / Focus:** Der Grund wird in 0.15s eine Stufe dunkler, Drücken versetzt um 1px. Fokus ist ein 2px-Ring mit 2px Abstand.
- **Secondary / Ghost:** Weiß mit kräftiger Linie, oder randlos für Nebenaktionen.
- **Danger:** Rot gefüllt für die endgültige Aktion, randlos in Rot als Einstieg dorthin.
- **Umschalter:** Gedrückt mit Petrol-Schleier und Petrol-Rand.

### Chips
- **Style:** Raumwerte als Pille im Vertieften Grau mit kräftiger Linie, direkt in der Zeile änderbar.
- **State:** Unbestätigte Werte ohne Füllung und gedämpft, inaktive blass.

### Cards / Containers
- **Corner Style:** 12px.
- **Background:** Weiß auf Papiergrau.
- **Shadow Strategy:** Keiner, siehe Elevation & Depth.
- **Border:** Haarlinie.
- **Internal Padding:** 1rem 1.1rem.

### Inputs / Fields
- **Style:** Weiß, kräftige Linie, 8px, Innenabstand 0.45rem 0.75rem.
- **Focus:** Petrol-Ring, Textmarke in Petrol.
- **Disabled:** Auswahlfelder und Schalter mit 60 % Deckkraft.

### Navigation
Pillen mit Symbol und Text in Gedämpfter Tinte. Hover im Vertieften Grau, aktuelle Seite auf Petrol-Schleier. Auf schmalen Schirmen enger gesetzt, Text bleibt sichtbar.

### Tabs
Pillenleiste im Vertieften Grau, das gewählte Tab liegt weiß und leicht abgehoben darin.

### Status und Meldungen
Die Statuspille zeigt Punkt und Text. Der Zustandspunkt pulsiert nur, während der Roboter reinigt. Meldungen erscheinen unten mittig in Tinte, Fehler in Rot. Warnungen auf der Seite haben getönten Grund, Rand und Symbol.

### Karte
Das Hauptwerkzeug der Anwendung. Räume sind farbige Flächen mit Namen, ausgewählte werden kräftiger und bekommen einen 3px starken dunklen Rand. Darüber liegen Zonen, Wände, Fahrspur und Roboter. Linien und Symbole haben Umriss oder Schein, damit sie auf jeder Raumfarbe lesbar bleiben. Die Zeile über der Karte nennt den nächsten Schritt.

### Raumliste
Zeilen ab 2.75rem mit Farbpunkt, Name und Nummer. Die Auswahl ist mit der Karte gekoppelt und liegt auf Petrol-Schleier mit Petrol-Rand.

## Do's and Don'ts

### Do:
- **Do** Petrol für Handlung, Auswahl, Bearbeitung und laufende Vorgänge einsetzen, auf Karte und im Status auch kräftiger.
- **Do** Zustände zusätzlich zur Farbe mit Text, Symbol oder Form zeigen.
- **Do** kurze Hinweise setzen, wo Folgen oder Unterschiede nicht offensichtlich sind, wie im Bereich „Karte“.
- **Do** Werte und Aktionen kompakt halten und bei Touch auf 2.75rem vergrößern.
- **Do** jede Änderung in Hell und Dunkel prüfen und reduzierte Bewegung respektieren.
- **Do** in der Du-Form schreiben, freundlich und knapp.

### Don't:
- **Don't** erklären, was Beschriftung oder Symbol schon sagen.
- **Don't** Kürzel, CamelCase oder durchgehende Großschreibung in Oberflächentexten verwenden. Rohbezeichner gehören in die Diagnose.
- **Don't** einen zweiten Akzent oder dekorative Farbverläufe einführen.
- **Don't** ruhende Karten mit Schatten versehen.
- **Don't** Schriften oder andere Dateien aus dem Internet laden.
