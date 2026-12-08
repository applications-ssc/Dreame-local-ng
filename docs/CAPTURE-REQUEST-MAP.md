# Capture: Lädt der Z60 nach REQUEST_MAP hoch oder geht er direkt zur Cloud?

Offene Frage (Punkt 5): Nach `REQUEST_MAP` (siid 6 / aiid 1, "Karte anfordern" in
der Dreame-UI) soll der Roboter Karten-Dateien (Slots 8, 9, 9.frame …)
hochladen. Entweder fragt er uns per `_sync.gen_tmp_presigned_url` nach
Upload-URLs und lädt zu `http://<lan_ip>:19980/...` hoch, oder er nutzt eigene
Cloud-Ziele. Ein Mitschnitt auf der Roboter-IP entscheidet das.

## Vorbereitung

- Mitschneiden muss ein Rechner, der den Roboterverkehr **sieht**: der
  Docker-Host im ROBO-LAN (Schnittstelle des ROBO-LAN, nicht des USER-LAN),
  ein Router mit Mirror-Port oder ein Linux-Router zwischen Roboter und Internet.
  Ein Host nur im USER-LAN sieht nichts.
- `tcpdump` mit root-Rechten, Roboter-IP bekannt (`ROBOT_IP`), IP des Cloud-Ersatz-
  Hosts im ROBO-LAN (`lan_ip`, dorthin zeigen die Upload-URLs).
- Cloud-Ersatz läuft (`LOG_LEVEL=info` genügt), Roboter ist online und verbunden.

## Ablauf

1. Capture starten (Standard 180 s, bricht selbst ab):
   ```sh
   ROBOT_IP=192.168.10.50 IFACE=eth1 ./tools/capture_request_map.sh 180
   ```
   (`192.168.10.50` und `eth1` durch die echte Roboter-IP und die Schnittstelle im
   ROBO-LAN ersetzen; es muss eine IPv4-Adresse sein, kein Hostname.)
2. Gleich danach in der Dreame-UI "Karte anfordern" drücken und **sofort** die
   Zeit notieren: `date -u +%Y-%m-%dT%H:%M:%SZ`
3. Bis zum Ende des Captures warten (der Roboter braucht nach dem Befehl teils
   mehrere Sekunden bis Minuten). Wenn möglich zusätzlich "Schnellkartierung"
   **nicht** auslösen – nur ein Befehl pro Capture, sonst ist die Zuordnung unklar.
4. Auswerten:
   ```sh
   python3 tools/analyze_capture.py robo-....pcap --robot $ROBOT_IP \
       --local-ip <lan_ip> --marker 2026-12-08T10:15:30Z
   ```
   Die Broker-Ports 19973 und 19974 (MOVA) kennt der Analyzer; weitere Ports
   mit `--broker-port <port>` angeben, damit MQTT-Verkehr nicht als Upload zählt.
5. Parallel die Container-Logs sichern (`docker logs --since 10m <container>`):
   Zeilen `Sync-Anfrage: _sync.gen_tmp_presigned_url`, `Upload-URLs erzeugt`,
   `-> PUT …` und `Upload gespeichert`.

## Ergebnis lesen

| Befund | Bedeutung |
|---|---|
| `LOKALER-UPLOAD` zu `<lan_ip>:19980` mit großem Upstream, Log zeigt `Upload gespeichert` | Der Roboter lädt lokal hoch. Wenn trotzdem keine Karte erscheint, liegt es an Namen/Pfad (siehe `ali_dreame/<uid>/<did>/<n>`), nicht am Weg. |
| Log zeigt `Upload-URLs erzeugt`, aber **kein** Flow zu `<lan_ip>:19980` | Der Roboter erreicht den Upload-Port nicht: Port 19980 im ROBO-LAN nicht gebunden/gefiltert, oder er lehnt die URL (HTTP, IP statt Hostname) ab → `upload_scheme`/`upload_host` prüfen. |
| `CLOUD-UPLOAD?` zu einem Dreame-/Alibaba-Host (SNI/DNS-Name in der Tabelle), kein `gen_tmp_presigned_url` im Log | Der Roboter geht direkt zur Cloud; unsere Presigned-URLs werden gar nicht abgefragt. Dann müssen DNS-Rewrite (Name aus der Tabelle auf `<lan_ip>`) bzw. ein TLS-Endpunkt auf 8443 her. |
| weder lokal noch Cloud groß | Roboter hat nichts hochgeladen (Befehl nicht angekommen, im Dock ohne Änderung). Capture mit laufender oder frisch beendeter Reinigung wiederholen. |

TLS-Inhalte bleiben verschlüsselt; für die Entscheidung reichen Ziel, Port,
SNI/DNS-Name und die Bytemengen. Für Klartext der Cloud-Verbindung gibt es
`tools/run_capture.sh` (mitmproxy, braucht DNS-Rewrite auf den Proxy).

## Was ich zur Auswertung brauche

- Ausgabe von `analyze_capture.py` (Tabelle + Urteil)
- Logzeilen aus Schritt 5
- Roboter-IP/`lan_ip` bitte anonymisieren, wenn du es teilst; die `.pcap` selbst
  muss nicht geteilt werden.
