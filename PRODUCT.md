# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Beliebige Personen mit Zugriff auf die Anwendung, meist im Haushalt oder im eigenen Home-Assistant-Umfeld. Sie steuern Dreame- und MOVA-Saugroboter lokal, am Handy oder am Desktop. Unterschiedliche Rollen oder Rechte sind nicht vorgesehen: Wer die UI erreicht, darf alles.

## Product Purpose

Dreame Local NG ist ein lokaler Ersatz für die Dreame-Cloud und die Dreame-App. Die Kernfunktion ist der lokale Betrieb des Roboters mit möglichst allen Features, ohne Internetanbindung und ohne Datenübermittlung an Dritte. Die Web-UI ersetzt die App nur deshalb zwingend, weil die offizielle App nicht auf die lokale Cloud zugreifen kann. Zugleich ist der Server die Datenquelle für die Home-Assistant-Integration von Tasshack.

## Positioning

Vollständiger lokaler Betrieb statt Herstellercloud: Steuerung, Karte, Räume, Raumlisten, Sicherungen und Diagnose laufen im eigenen Netz.

## Operating Context

- Läuft als Home-Assistant-Add-on oder eigener Container, auch hinter HA-Ingress und Reverse-Proxys (relative URLs).
- Roboter und Nutzer können in getrennten Netzen sitzen.
- Bereiche der UI: Übersicht, Karte & Räume, Raumlisten, Sicherungen, Diagnose; Karte mit Zonen, Wänden, Fahrspur und Raumaktionen.
- Sprachen: Deutsch und Englisch, Browsersprache beim ersten Aufruf.

## Capabilities and Constraints

- Vue 3, TypeScript, Pinia, vue-i18n; Bausteine unter `components/base/`.
- Kein fester Text in Komponenten, alle Texte in `locales/`.
- Befehle gehen an den echten Roboter; keine geratenen Nutzlasten.
- Nicht festgelegt: Barrierefreiheitsstandard, Marke oder Logo.

## Brand Commitments

Ton: freundlich mit Du, eher knapp, nicht kumpelhaft. Begriffe dürfen technisch sein, müssen aber allgemeinverständlich bleiben. UI-Texte sind benutzerfreundlich, ohne kryptische Kürzel, CamelCase oder Großbuchstaben-Wörter.

## Evidence on Hand

Screenshots der bisherigen Überarbeitung unter `docs/ui-redesign/`, Aufbau der UI in `docs/WEB-UI.md`. Keine Nutzerzahlen, Referenzen oder Marken-Assets vorhanden; nichts davon erfinden.

## Product Principles

1. Lokal zuerst: keine Funktion darf Internet oder Dritte voraussetzen.
2. Möglichst alle Features des Roboters erreichbar machen, nicht nur die häufigsten.
3. Alltagsaufgaben sind einfach, technische Tiefe bleibt verfügbar, aber verständlich benannt.
4. Jede Aktion am Roboter ist nachvollziehbar und stützt sich auf belegte Befehle.
5. Gleiche Bedienung am Handy und am Desktop.
