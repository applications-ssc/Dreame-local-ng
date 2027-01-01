# Dreame lokal entkoppeln — Machbarkeitstest

Stand: 2026-10-25 · Ziel: Roboter aus der Dreame-Cloud holen, d. h. die
Cloud-Rolle lokal nachbauen („Cloud-Emulator"), nicht die App ersetzen.

---

## 1. Ist-Zustand (gemessen)

| Position | Wert |
|---|---|
| Roboter-IP | `10.10.48.55` (ping ok, ~7 ms) |
| PTR / Hostname | `dreame_vacuum_r2469a.localdomain` → Modell `dreame.vacuum.r2469a` |
| Offene TCP-Ports | **keine** (80, 443, 1883, 8883, 13267, 19973, 54321, 6668, 8080, 8443) |
| miIO/UDP 54321 | keine Antwort auf `21310020…`-Hello |
| mDNS `_miio._udp` | nur ein fremder `roborock-vacuum-s5` im Netz |
| DNS-Server | `10.10.48.3` (AdGuard Home, UI erreichbar, API = 401 → Login nötig) |
| Gateway | `10.10.48.1` |
| Mac | `10.10.48.124` (en1), DNS = 10.10.48.3 |

**Fazit:** Der Roboter ist ein reiner Cloud-Client. Der früher übliche
lokale Weg über miIO/UDP 54321 ist bei dieser Firmware tot. Es gibt keinen
lokalen Angriffspunkt außer „Cloud spielen".

## 2. Die Cloud-Endpunkte des Roboters

Aus dem Referenz-Client (Tasshack/dreame-vacuum v2.0.2, `protocol.py`) und
per TLS-Probe verifiziert:

| Zweck | Host | Port | Zertifikat des echten Servers |
|---|---|---|---|
| HTTP-API (Login, Kommandos, Karten) | `{region}.iot.dreame.tech` (z. B. `eu.`) | `13267` | RapidSSL/DigiCert, `CN=*.iot.dreame.tech` — **öffentliche PKI** |
| MQTT (Roboter ↔ Cloud) | `bindDomain`, z. B. `10000.mt.eu.iot.dreame.tech` | dynamisch, z. B. `19973` | **hausgemachte PKI**: `CN=iot.dreame.tech` ← `CN=GlobalSign Organization Validation CA` ← `CN=GlobalSign Root CA`, alle mit `notBefore 1969`, `notAfter 2969` und eigenen Schlüsseln |

Der MQTT-Broker gibt sich also als GlobalSign aus, verwendet aber eine
eigene, selbstsignierte Kette (SPKI ≠ echtes GlobalSign-Root). Das ist der
wichtigste Einzelfund für die Machbarkeit (siehe §4).

Der Roboter löst laut öffentlichen Beobachtungen (L40 Ultra, Reddit) ständig
`10000.mt.eu.iot.dreame.tech` auf – d. h. er benutzt DNS, kein Hardcoding.
Ein DNS-Rewrite in AdGuard ist damit der Hebel.

## 3. eMudhra-Teil: funktioniert technisch (bewiesen)

Die acht im Oktober 2026 kompromittierten eMudhra-Intermediate haben
P-384-Schlüssel, die nur 1…255 sind. Aus den öffentlichen Zertifikaten
lassen sie sich in Sekunden rekonstruieren (`mitm/gen_ca.py`):

```
EM DV TLS CA - G3B   d=156      EM DV TLS CA - G3C   d=230
EM OV TLS CA - G3B   d=155      EM OV TLS CA - G3C   d=4
EM EV TLS CA - G3B   d=115      EM EV TLS CA - G3C   d=56
EM OV CS CA - G3B    d=66       EM OV CS CA - G3C    d=237
```

Die Varianten mit **Sectigo-Cross-Sign** („AAA Certificate Services") sind
der interessante Fall: AAA/Comodo ist in praktisch jedem alten CA-Bundle
(und damit potenziell in der Roboter-Firmware). Verifikation mit *nur* dem
AAA-Root:

```
openssl verify -CAfile src/aaa-certificate-services.pem \
  -untrusted certs/leaf_EM_DV_TLS_CA_-_G3B__sectigo.pem \
  certs/leaf_EM_DV_TLS_CA_-_G3B__sectigo-leaf-only.pem
→ OK   (für alle 8 Ketten)
```

Ende-zu-Ende-Test mit mitmproxy 12.2.3 (TLS-Terminierung + Weiterleitung an
den echten Broker, Client vertraut nur AAA):

```
TLS OK: TLSv1.3 TLS_AES_256_GCM_SHA384
--> CONNECT client_id='p_deadbeef…' username='1234567890'
<-- CONNACK return_code=5        (Broker: not authorized — erwartet, Fake-Creds)
```

Damit ist die komplette MITM-Kette bewiesen: Zertifikat wird akzeptiert,
Verbindung wird entschlüsselt, MQTT wird mitgelesen, Weiterleitung an die
echte Cloud funktioniert.

**Wichtige Einschränkung:** Ob der *Roboter* AAA/Comodo (oder irgendeinen
öffentlichen Root) überhaupt prüft, ist offen. Prüft er das Serverzertifikat
gar nicht – was die gefälschte GlobalSign-Kette nahelegt –, ist eMudhra
sogar überflüssig und jedes Zertifikat genügt. Pinnt er stattdessen die
Dreame-eigene Root, hilft eMudhra nicht und der Weg ist zu, solange wir
keinen Firmware-Zugriff haben.

## 4. Was der Roboter spricht (App-Layer)

Aus dem Referenz-Client, sehr gut nachvollziehbar:

* MQTT 3.1.1 über TLS, Login per **Username/Password** (kein Client-Zert).
* Topics: `/{status|…}/{did}/{uid}/{model}/{country}/`
* Nutzlast: **reines JSON**, kein AES, kein Protobuf:
  `{"data": {"did": …, "id": …, "method": "get_properties"|"action"|…, "params": …}}`
* Die Krypto (AES-ECB-Header `dreame-rlc`, MD5-Signaturen, OAuth) sitzt nur
  in der **App↔HTTP-API**, nicht auf der Geräte-MQTT-Strecke.
* `did`, `uid`, `model`, `bindDomain` liefert `…/iotuserbind/device/listV2`.
* Kommandos gehen über `…/dreame-iot-com-{shard}/device/sendCommand` an die
  API, die sie intern auf MQTT publiziert.

Für einen lokalen Emulator heißt das: MQTT-Broker mit beliebiger
Authentifizierung + JSON-Handling + TLS. Kein Nachbau der App-Krypto nötig.

## 5. Urteil

| Baustein | Status |
|---|---|
| Cloud-Protokoll verstanden | ✅ vollständig (Referenz-Client + Capture) |
| Geräte-App-Layer trivial (JSON/MQTT) | ✅ |
| Zertifikat für MITM erzeugbar | ✅ (eMudhra, 8 Ketten, gegen AAA verifiziert) |
| MITM-Pfad technisch lauffähig | ✅ (mitmproxy, Ende-zu-Ende getestet) |
| Umleitung des Roboters | ⛔ braucht DNS-Rewrite (AdGuard-Login) oder ARP/pf (sudo) |
| Server-Verifikation im Roboter | ❓ **entscheidend** — nur vor Ort testbar |
| Lokaler Broker (mosquitto o. ä.) | ✅ sofort machbar, sobald Zertifikat akzeptiert wird |

**Erwartung:** Wenn der Roboter die TLS-Kette nicht streng prüft (Indiz:
die Broker-Kette ist selbst für GlobalSign ungültig), ist die Entkopplung
in wenigen Tagen Arbeit erledigt. Wenn er auf die Dreame-Root pinnt, ist
der saubere Weg nur über Firmware (OTA-Image analysieren/patchen) möglich.

## 6. Nächste Schritte (blockiert durch fehlende Zugänge)

1. **AdGuard-Login** (oder Rewrites selbst anlegen):
   `*.iot.dreame.tech`, `*.dreame.tech`, `*.iot.dreametech.com` → `10.10.48.124`.
   Danach im Query-Log von `10.10.48.55` die tatsächlich angefragten Namen
   und Shards ablesen.
2. **Port des Brokers** für dieses Gerät: `bindDomain` aus der Cloud holen
   (`mitm/login_probe.py`, läuft lokal, gibt keinen Token aus) oder in der
   Home-Assistant-Integration per Debug-Log mitlesen. Ohne Port kein Listener.
3. **Capture starten** (`mitm/run_capture.sh`) und den Roboter wecken
   (App öffnen / Reinigung starten). Entscheidend ist, ob der TLS-Handshake
   durchläuft oder der Roboter abbricht.
4. Bei Abbruch: ClientHello trotzdem auswerten (SNI, ALPN, Cipher) und
   Firmware-Image (OTA) ziehen → REA-Analyse der TLS-Validierung.

## 7. Dateien

```
mitm/gen_ca.py            eMudhra-Keys rekonstruieren + Leaf/CAs bauen
mitm/certs/               alle 8 Ketten, Wildcard-Leaf + Intermediate
mitm/addons/mqtt_dump.py  mitmproxy-Addon: ClientHello + MQTT-Decoder
mitm/run_capture.sh       Reverse-Proxy 19973 (MQTT) + 13267 (API)
mitm/login_probe.py       bindDomain/did/model aus der Cloud holen
mitm/src/                 Zertifikate (impacted-intermediates.json, AAA-Root)
```

Hinweis: Die eMudhra-Schlüssel sind öffentlich ableitbar (schwache
Key-Generierung), es wird nichts „gestohlen". Der Einsatz ist hier nur
gegen das eigene Gerät im eigenen Netz gedacht; Zertifikate für fremde
Hosts zu erzeugen wäre strafbar und ist nicht Teil dieses Setups.

---

## 8. Ergebnis des Gerätetests (25.10.2026, 13:51)

Der Roboter wurde neu gestartet, DNS-Rewrite aktiv, Capture-Proxy auf
`19973`. Ergebnis nach 5 Verbindungsversuchen, alle identisch:

```
[13:51:30][10.10.48.55:33932] client connect
Client TLS handshake failed. The client does not trust the proxy's
certificate for 10000.mt.eu.iot.dreame.tech (tlsv1 alert unknown ca)
```

**Der Roboter prüft das Serverzertifikat und vertraut keinem öffentlichen
Root.** Damit ist der eMudhra-Weg für das Gerät tot. Die Kette (Leaf ←
`EM DV TLS CA – G3B` ← `AAA Certificate Services`) ist gegen AAA gültig
und wurde von einem App-Client (`10.10.50.3`, Flutter) auch akzeptiert —
der Roboter lehnt sie ab.

ClientHello des Roboters:
`sni=10000.mt.eu.iot.dreame.tech`, 23 Cipher, KEIN ALPN, KEIN
status_request, Extensions `[0,11,10,35,22,23,13,43,45,51]` → **mbedTLS 3.x**
mit `VERIFY_REQUIRED` und eigenem CA-Store (Dreame-Root). Öffentliche CAs
sind dort nicht enthalten (AAA/Comodo fehlt, obwohl seit 2004 in jedem
Bundle) → **Pinning auf die Dreame-PKI**.

Konsequenz: Ein lokaler Broker kann nur funktionieren, wenn der Trust
Anchor auf dem Gerät geändert wird. Ohne Firmware-Zugriff (UART/Exploit)
ist das nicht erreichbar. Die Dreame-Root-Keys sind sauber generiert
(RSA-2048, keine gemeinsamen Primfaktoren mit dem Intermediate) — kein
Shortcut.

### Gerätedaten (aus der Cloud-API)

```
model        dreame.vacuum.r2469a   ("L10s Ultra Gen 2")
fw           4.3.9_1642
mac          70:C9:32:8D:C1:B5
did          909669328
uid          VB847569
bindDomain   10000.mt.eu.iot.dreame.tech:19973
productId    10335
```

### Was der Test zusätzlich geliefert hat (alles verwertbar)

* **API-Auth:** `authorization: Basic <app>` + **`dreame-auth: <JWT>`**
  (nicht Bearer), `dreame-rlc` (AES-ECB `region|lang|ccode`), `dreame-meta`,
  `tenant-id: 000000`, Body mit `sign` (MD5 über sortierte Felder + ms + CID)
  und `timestamp`.
* **Endpunkte:** `/dreame-auth/oauth/token`, `…/iotuserbind/device/listV2`,
  `…/iotuserbind/device/info`, `…/iotstatus/devOTCInfo`,
  `…/device/sendCommand`, `…/iotfile/getDownloadUrl`,
  `/file-bridge/user/getDeiviceFile`.
* **MQTT:** `CONNECT` mit `client_id=p_<uid>_<hash>`, `username=<uid>`,
  `password=<JWT>`; Topics `/msg/<uid>/`, `/status/<did>/<uid>/<model>/#`,
  `/w/<did>/`. Nutzlast reines JSON, z. B.
  `{"id":101,"did":909669328,"data":{"id":101,"method":"properties_changed","params":[{"did":"…","siid":14,"piid":4,"value":2}]}}`
* **Kommando-Roundtrip verifiziert:** `sendCommand` → HTTP 200 →
  `{"code":0,"data":{"id":9001,"result":[{"siid":14,"piid":4,"value":3}]}}`
* **Karten-Download** läuft über `iotfile/getDownloadUrl`
  (`filename=ali_dreame/<uid>/<did>/8`).

### Revidiertes Urteil

| Baustein | Status |
|---|---|
| Protokoll vollständig verstanden | ✅ inkl. Auth, Signatur, Topics, Kommandos |
| App-Seite MITM-fähig | ✅ (Flutter-Client akzeptiert eMudhra) |
| Lokaler Broker implementierbar | ✅ (`mitm/local_broker.py`) |
| **Roboter akzeptiert ihn** | ❌ **pinning, `unknown_ca`** |
| Ohne Cloud-Betrieb | ⛔ erst nach Änderung des Trust Anchors |

Verbleibende Wege, in absteigender Erfolgswahrscheinlichkeit:

1. **Firmware/UART:** Gerät öffnen, serielle Konsole, CA-Bundle ersetzen
   bzw. `authmode` patchen, dann DNS auf lokalen Broker.
2. **Matter:** nur neuere Modelle (Gen 3 / 2025+); beim L10s Ultra Gen 2
   nicht vorhanden.
3. **Mi-Home-Bindung:** falls das Modell sich in Mi Home pairen lässt,
   gäbe es einen miio-Token und Port 54321 → lokaler Weg ohne TLS.
   Aktuell antwortet 54321 nicht (Dreame-Bindung).
4. **Hybrid:** Roboter bleibt in der Cloud, Steuerung über lokal
   nachgebaute API (Zugangsdaten/Token gehören dem Nutzer, keine App nötig).

---

## 9. APK-Analyse (Dreame Home 2.6.6.3, `com.dreame.smartlife`)

XAPK von APKMirror, `libapp.so` (Flutter AOT, 21 MB) aus `split_config.arm64_v8a.apk`
extrahiert und Strings ausgewertet.

### Vollständige API-Oberfläche (Auszug)

```
/dreame-auth/oauth/token                     /dreame-auth/v2/oauth/sms
/dreame-user-iot/iotuserbind/device/{listV2,info,del,rename,pair,pairQRKey}
/dreame-user-iot/iotstatus/{devOTCInfo,props}
/dreame-user-iot/iotmqttdomain/v2/list       /dreame-user-iot/iotfile/getDownloadUrl
/dreame-user-iot/iotuserbind/deviceLogPackage
/dreame-user-iot/smarthome/{home,room,scene}/…
/dreame-messaging/user/device-messages[/v2]  /dreame-messaging/user/message-settings
/dreame-product/public/…                     /dreame-product/upgrades/{appplugin,h5plugin,sdk}
/dreame-system/appCommonUrl/queryUrlByCountryBatch
/dreame-third-video/tx/…                     /dreame-log/common/log/report
```

### OTA-Mechanismus in der App

```
OTAServerManager, OTAServerModule, com.dreame.flutter/module_ota_server
/otainfo, /http_server_downloads, otaFilePath, clearFirmwareDirectory
"firmwareDevelopType", "showLevelUpgradeType", "hasNewVersion", "downloadUrl"
"The specified OTA file does not exist"
```

→ Die App betreibt einen **lokalen OTA-Server** und hält das Firmware-Paket
im App-Speicher (`otaFilePath`). Der Download der Firmware läuft über die
App, nicht direkt vom Roboter. Ein fest verdrahteter Cloud-Endpunkt für
OTA existiert nicht in den Strings; die Update-Info kommt aus dem
Cloud-Flow/MQTT.

### Zertifikatsmaterial in der App (wichtig!)

| Datei | Inhalt |
|---|---|
| `res/raw/dev_cacert.crt` | **Dreame-Root** „GlobalSign Root CA", Serial `FBCC2B77C55D4120`, 1969–2969 — **identisch mit dem Root der Broker-Kette** |
| `res/raw/uat_cacert.crt` | gleiche PKI, UAT-Variante (Serial `0AA9F4D0…`) |
| `assets/…/cert/cacert.pem` | Root + Intermediate „GlobalSign Organization Validation CA" |
| `assets/…/cert/client.pem` | Client-Zert `CN=client`, ausgestellt vom Dreame-Intermediate, RSA-2048, **ohne EKU/SAN** |
| `assets/…/cert/client.key` | passender RSA-Private-Key (PKCS#1) |
| `res/raw/{dev,uat}_client.p12` | PKCS#12-Keystores (passwortgeschützt, Kandidaten bisher negativ) |
| `res/raw/{ca,client,key}.bks`, `assets/*.bks` | BKS-Keystores (u. a. Dreame-Root) |

Damit ist der **Trust Anchor des Roboters exakt bekannt** (der gefälschte
GlobalSign-Root aus `dev_cacert.crt`). Ein Serverzertifikat mit passendem
CN ist damit nicht ableitbar — aber das Client-Keypair ist ein
Dreame-signiertes Zertifikat und wird als Server-Zertifikat getestet.

### Nebenbefund OSS

`iotfile/getDownloadUrl` liefert signierte URLs der Form
`https://dreame-eu.iot.dreame.tech/iot/tmp/000000/ali_dreame/<uid>/<did>/<n>?Expires=…&Signature=…`
(Bucket privat, Listing = 403). Der `.iot.dreame.tech`-Rewrite fängt auch
diese Hosts ab — für App-Tests muss `dreame-eu.iot.dreame.tech` und
`oss.iot.dreame.tech` ausgenommen werden.

---

## 10. Durchbruch: lokale Steuerung funktioniert (25.10.2026, 14:09)

Die App enthält ein **von der Dreame-CA signiertes Client-Zertifikat samt
Private Key** (`client.pem` + `client.key`, CN=client, ohne EKU/SAN). Der
Roboter prüft offenbar nur die Kette, **nicht** Hostname/EKU. Damit ist er
MITM-fähig und ein lokaler Broker kann sich als Cloud ausgeben.

### Roboter-MQTT (vollständig mitgeschnitten)

```
client_id  device_909669328
username   909669328
password   0AHPos52SVq7ZvaY          (16 Zeichen, gerätefest)
keepalive  30
subscribe  /ctrl/909669328/         /result/909669328/
publish    /w/<did>/                (QoS2, Heartbeat)
           /pair/<did>/<uid>/<model>/      dev_start (domain, ver, uid, model, …)
           /status/<did>/<uid>/<model>/<region>/
           /query/<did>/<uid>/<model>/<region>/
           /recv/<did>/<uid>/<model>/<region>/
cloud→dev  /ctrl/<did>/             /result/<did>/
```

Kommando-Envelope (Cloud → Gerät), verifiziert:

```json
{"mid":46066993,"did":"909669328","id":88888,"method":"action","from":"userIot",
 "params":{"did":"909669328","siid":99,"in":[{"value":"","piid":10}],"aiid":2}}
```

Antwort des Roboters:

```json
{"id":88888,"did":909669328,"data":{"id":88888,"result":
 {"did":"909669328","siid":99,"aiid":2,"out":[],"code":0}}}
```

### Lokaler Broker (`mitm/local_broker.py`)

Läuft mit `certs/dreame_server_chain.pem` (Dreame-Client-Cert + Intermediate)
und `certs/dreame_server.key`. Funktionen: CONNECT (jede Auth), SUBSCRIBE,
PUBLISH QoS0/1/2, `local.query_time`-Antwort, Kommando-Injection über
FIFO `/tmp/dreame_cmd`.

**Verifiziert:** Roboter verbindet sich, abonniert `/ctrl/` + `/result/`,
sendet Status; injiziertes Kommando wird ausgeführt (`code:0`), Antwort
kommt auf `/recv/`. **Die Cloud ist damit vollständig aus dem Pfad.**

### Konsequenz für die Firmware-Frage

Die Firmware wird **nicht mehr benötigt**, um den Trust Anchor zu ändern —
das App-Zertifikat erfüllt denselben Zweck. Wer das Image trotzdem will
(z. B. für tiefere Analyse), hat jetzt zwei einfache Wege:

1. **OTA-Mitschnitt:** mitmproxy läuft mit dem Dreame-Client-Cert; Roboter
   bleibt in der Cloud, App löst Update-Check aus → `/ctrl/`-Kommando und
   Firmware-URL werden mitgeschnitten.
2. **UART/Flash-Dump** am Gerät (unabhängig von OTA-Signaturen).

---

## 11. Add-on: `dreame-local` (HA)

Vollstaendige lokale API mit HA-Anbindung. Aufbau:

```
dreame-local/
  config.yaml / Dockerfile / run.sh / requirements.txt / README.md
  app/main.py      Start, Optionen, Auto-Provisioning (DID aus MQTT-Login)
  app/broker.py    TLS-MQTT-Broker (QoS 0/1/2, SUBSCRIBE/PUBLISH/PING)
  app/device.py    Protokoll: Properties, Actions, Queries, Upload-URLs
  app/ha.py        MQTT-Discovery: vacuum, 15 Sensoren, 3 Selects, 3 Buttons
  app/web.py       Ingress-UI + REST (/api/state, /api/command, /upload)
  frontend/        Web-UI in Vue (siehe WEB-UI.md)
  app/mapping.json 371 Properties + 45 Actions + Enums (aus der Referenz)
  app/certs/       Dreame-Serverkette + Key (aus der App)
```

Verifiziert auf dem echten Geraet:

```
online=True  battery=100  state=CHARGING_COMPLETED/docked
suction=strong water=medium mode=sweeping
main_brush=93 side_brush=73 filter=86 sensor=78
36 Properties automatisch geladen
set_properties SUCTION_LEVEL -> code 0
action LOCATE -> code 0  (Roboter piept)
```

Der Roboter verbindet sich selbst mit dem Add-on (DID aus `device_<did>`,
UID/Modell aus `dev_start`), die Cloud ist nicht beteiligt. Karten-/Log-
Uploads werden unter `/data/uploads` gespeichert (Rendering noch offen).

Grenzen: Dreame-App zeigt das Geraet offline; Zeitplaene/DND werden nicht
verwaltet; Karten werden nicht gerendert.

### Presigned-URL-Format (Karten-Upload)

Der Roboter fordert beim Start bzw. etwa stündlich per
`/query/...` → `_sync.gen_tmp_presigned_url {"indexes":[0,1]}` Upload-URLs
an und erwartet die Antwort auf `/result/<did>/`:

```json
{"id":52,"result":{"urls":[
  {"url":"https://…/iot/tmp/000000/ali_dreame/VB847569/909669328/0",
   "method":"PUT","ok":true,
   "obj_name":"ali_dreame/VB847569/909669328/0",
   "expires_time":1793106404,"pwd":"…","index":0}
]}}
```

Entscheidend ist **`index`**: Ohne dieses Feld ordnet der Roboter die URL
keiner Kartendatei zu, verwirft sie stillschweigend und lädt nie hoch.
Zusätzlich muss die Download-URL der Integration eine Query enthalten
(`?Expires=…`), weil sie beim Wiederverwenden `&current=<ts>` anhängt –
ohne `?` landet das im Pfad und ergibt 404.

Ablauf: `REQUEST_MAP` (siid 6/aiid 1) → Roboter lädt Dateien 0…9 hoch →
`_sync.update_vacuum_mapinfo` (Status) → Integration holt die Dateien per
`getDownloadUrl`/`getOss1dDownloadUrl` und rendert die Karte.

### API-Kompatibilität: Räume ohne Decoder-Patch (ab 0.7.1)

Die Tasshack-Integration (v2.0.2) verwirft im Zweig
`saved_map_status == 2` die Segment-IDs. Statt die Integration zu patchen,
liefert das Add-on den I-Frame jetzt im **frame_map-Format** aus:

- JSON-Flag `fsm = 1` → der Decoder nimmt den `frame_map`-Zweig, der
  Segment-IDs erhält.
- Rohpixel werden auf diese Kodierung umgestellt:
  - Raum 1–60: `segment_id << 2` (bis 0.13.1 nur 1–6, höhere Räume wurden zu Wand)
  - Wand: `252` (Segment 63)
  - Boden: `248` (Segment 62)
  - Unbekannt: `244` (Segment 61)
  - alles andere: Wand
- `ris = 2` bleibt gesetzt, damit `has_saved_map` und die Kartenaktionen
  verfügbar sind.

Ergebnis mit **unveränderter** Integration:

```text
camera.l10s_ultra_gen2_map
  rooms: 1,2,3,4,5,6  (alle mit x0/y0/x1/y1)
```

Seit der Umstellung in Abschnitt 14 gilt das nur noch, wenn der Roboter selbst keinen
brauchbaren I-Frame geliefert hat.

Der frühere `map.py`-Patch (Backup `map.py.bak`) ist damit **nicht mehr
nötig**. Die Originaldatei kann aus dem Backup wiederhergestellt werden;
HACS-Updates der Integration sind wieder unkritisch.

### Kartenausrichtung im WebUI

Der Roh-Kartenframe ist von unten nach oben gespeichert. Die Integration
rendert deshalb mit `y = height - 1 - raw_y`. Das Add-on-WebUI macht das
seit 0.6.2 genauso — inklusive Raum-Boxen, Roboterposition, Spur, Zonen
und Klick-/Teilungskoordinaten. Ohne diese Spiegelung wirkt die Karte
vertikal spiegelverkehrt.

## 12. Kartenslots, Sicherungen und Raumeinstellungen (MOVA Z60 Ultra Roller, 11.12.2026)

Gemessen mit `tools/map_inventory.py` an einem r9540h (EU). Roboter-IDs und
Zugangsdaten stehen nicht in diesem Abschnitt.

### Slots im Upload- und Archivordner

| Slot | Inhalt (belegt) |
|---|---|
| 0, 1 | Karten-Frames (Typ `I`), Reinigungsprotokoll (`iscleanlog`), mit `tr`, `tl`, `cleanset` und eingebetteter gespeicherter Karte `rism` |
| 2 bis 6 | P-Frames (Teil-Updates, Größe 0x0) |
| 8 | JSON-Liste mit einem Eintrag |
| 9 | Kartenliste `{curr_id, mapstr[]}`; hier genau eine Karte (`multi_map_cnt` 1, `ismultiple` 0). `MAP_LIST` (siid 6 / piid 8) ist nur ein Zeiger `{object_name, md5}` auf diese Datei, `RECOVERY_MAP_LIST` (piid 9) auf Slot 8. |
| 100 bis 102 | Kartensicherungen: bzip2-tar mit `<id>/…`, `ai/<id>/…`, `divide/<id>/*.png` (rund 8 MB entpackt) |

* `RobotMultiMapEnable: 1` heißt nur, dass die Funktion aktiv ist. Mehrere Karten gibt es nur, wenn `mapstr` mehrere Einträge hat.
* **Karte sichern** (Web-UI, `backup_map`, siid 6 / aiid 3) erzeugt einen neuen Eintrag in den Sicherungsslots (bestätigt am 11.12.2026; die Web-UI zeigt sie unter *Sicherungen*).
* Raster der Slot-0-Frames (z. B. 350x584) und der Kartenliste (z. B. 411x643) unterscheiden sich; die IDs im Frame und `curr_id` können abweichen (hier 1 gegen 15).

### Raumdaten

* `seg_inf[<Raum>]` (Slot 9): `name` (Base64, UTF-8), `type`, `index`, `material` (1 = Holz, 2 = Fliese), `direction` (0 = horizontal), `nei_id`.
* `cleanareaorder`: Liste aus `{Raum: Position}`.
* `cleanset[<Raum>]` (Frame aus Slot 0/1): Liste aus 7 Werten. Layout laut MOVAhome-Plugin (APK-Analyse, siehe `roomattrs.py`) und Tasshack-`map.py`:
  `[Saugstufe, Wasser, Wiederholungen, Reihenfolge, Modus, mopEffect, mopTemperature]`.
  Tasshack speichert das Wasser um 1 erhöht (3 entspricht `water_volume` 2). `mopEffect` ist ein Bitfeld (gemessen 546 = `0x222`: Route 2, Wasserstufe 2, Wischeffekt 2); `mopTemperature` wird beim r9540h nicht unterstützt (gemessen 0).
* Der Befehl zum Setzen der Werte ist hier nicht belegt (Tasshack baut die Liste `[Raum, Saugstufe, Wasser+1, Wiederholungen, Modus]`; der Sendeweg stand nicht im lesbaren Teil).

## 13. Neue Karte / weitere Etage speichern (MOVA Z60 Ultra Roller, 29.12.2026)

Quellen: MOVAhome-Plugin `mova.vacuum.r9540h` (`index.android.bundle`, gelesen), Tasshack
`dreame-vacuum` v2.0.3 und v2.0.5 (gelesen, an den genannten Stellen inhaltsgleich) und ein
Praxistest am r9540h. Was nur aus dem Code stammt, ist als „gelesen“ markiert.

### Zustand der neuen Karte erkennen

Nach dem Ende einer Kartierung lädt der Roboter alle Slots hoch. Der Live-Frame (Slot 0/1)
trägt im JSON-Teil:

| Feld | Bedeutung |
|---|---|
| `curid` | Karten-ID der aktuellen Karte (nicht die Map-ID im Frame-Kopf). Diese ID nutzen alle Kartenbefehle. |
| `ris` | 2 = der Roboter führt die Karte als gespeicherte Karte und kennt seine Position darauf. Ungleich 2 = temporäre Karte (gelesen). |
| `rism` | eingebettete Karte (Base64/zlib wie ein Frame) mit eigenem JSON-Teil |
| `rism` → `suw` | **5** = neue Karte wartet auf das Speichern, Platz vorhanden. **6** = Limit erreicht, neue Karte wartet auf das Ersetzen (6 nur gelesen). Fehlt oder 0 = keine Entscheidung offen. |
| `multi_map_cnt` | zählte im Test die wartende Karte schon mit (2 bei einer gespeicherten Karte) |
| `completeFlag` | 1 = Lauf vollständig. Für das Speichern ohne Bedeutung (im Test 0). |

`suw` steht **nicht** auf der obersten Ebene des Frames, sondern im JSON-Teil von `rism`.
`api/mapcheck` zeigt es deshalb bisher nicht. In Slot 9 steht in diesem Zustand `curr_id` schon
auf der neuen ID, `mapstr` enthält aber nur die alten Karten.

Die HA-Meldung „Eine neue Karte wurde erstellt … maximale Anzahl speicherbarer Mehretagen-Karten
ist erreicht“ kommt von Tasshack, nicht vom Roboter. Tasshack zeigt sie bei aktivem
Mehretagen-Modus für `suw` 5 **und** 6 und sperrt so lange den Mehretagen-Schalter, die
Kartendrehung und „Karte sichern“. Sie belegt kein volles Limit.

### Befehle (alle siid 6 / aiid 2, JSON in piid 4; Antwort `piid 6` = 0 heißt nur „angenommen“)

| Zweck | JSON | Wann | Beleg |
|---|---|---|---|
| Neue Karte als weitere speichern | `{"cw":5}` | `suw` 5 | **am Roboter bestätigt**; Plugin, Tasshack |
| Neue Karte verwerfen | `{"cw":0}` | `suw` 5 oder 6 | gelesen |
| Gespeicherte Karte durch die neue ersetzen | `{"cw":1,"mapid":<Karten-ID der zu ersetzenden Karte>}` | `suw` 6, Mehretagen-Modus an | gelesen. Die ersetzte Karte ist laut App nicht wiederherstellbar. |
| Einzige gespeicherte Karte ersetzen | `{"cw":1}` | `suw` 6, Mehretagen-Modus aus | gelesen |
| Temporäre Karte speichern | `{"hsm":{},"mapid":<curid>}` | nur bei `ris` ungleich 2 | gelesen. Bei `ris` 2 und `suw` 5 angenommen, aber wirkungslos (dreimal getestet). |
| Temporäre Karte löschen | `{"cm":{},"mapid":-1}` | temporäre Karte vorhanden | gelesen |
| Karte wechseln | `{"sm":{},"mapid":<id>}` | Roboter muss auf dieser Karte stehen | bestehend |

Weitere Adressen: Mehretagen-Schalter siid 6 / piid 7 (1 = an). Kartenwechsel „manuell“ oder
„intelligente Erkennung“ siid 4 / piid 49 (gelesen). Sicherung wiederherstellen: Property
siid 6 / piid 10 mit `{"map_id":…,"map_url":…}`, Fortschritt in piid 11 (gelesen, nicht getestet).
`stateAiPostDeal` liegt auf siid 27 / piid 7; Wert 2 öffnet in der App nur den Dialog zur
Raumaufteilung und wird mit `{"confirm_sgm":1}` bestätigt (gelesen).

Kartierung starten (siid 4 / aiid 1): Clean & Map mit piid 1 = 2 und piid 10 = `"3"`,
Schnellkartierung mit piid 1 = 21. Laut App-Hinweis zum Haustyp „Mehrstöckig“ kehrt der Roboter
auf einer Etage ohne Station nach Kartierung oder Reinigung zum Startpunkt zurück.

Limit: Die Kartenliste der App rechnet mit höchstens 4 Karten, Tasshack mit 4 (Geräte mit
WLAN-Karte) oder 3. Das Limit der Firmware selbst ist nicht belegt.

### Praxistest 29.12.2026

Ausgang: eine gespeicherte Karte, Mehretagen-Modus an. Clean & Map auf einer zweiten Etage ohne
Station, Lauf wegen leeren Akkus abgebrochen (`completeFlag` 0), Roboter danach zur Station der
ersten Etage getragen.

1. Slot 0/1: `curid` = neue ID, `ris` 2, `rism`-Karten-ID = neue ID, `suw` 5. Slot 9: `curr_id` = neue ID, ein Eintrag (alte Karte).
2. `{"hsm":{},"mapid":<neue ID>}`: `piid 6` = 0, keine Änderung.
3. `{"cw":5}`: `piid 6` = 0. Binnen etwa einer Minute neue `md5` in `MAP_LIST` (siid 6 / piid 8) und neuer Slot 9.
4. Slot 9 danach: zwei `mapstr`-Einträge, beide Karten vollständig (alte Karte unverändert, neue Karte mit Raumaufteilung), `curr_id` = neue ID.

Belegt ist damit: `{"cw":5}` wirkt auch nach einem unvollständigen Lauf und auch dann, wenn der
Roboter nicht mehr auf der neuen Etage steht. Die `id` der `mapstr`-Einträge ist nur ein
Listenindex und wird neu vergeben (die neue Karte bekam 0, die alte 1).

### Notizen für die Umsetzung in der Web-UI (noch nicht gebaut)

Ablauf, wie ihn die App vorgibt:

1. **Vorbedingungen prüfen:** Mehretagen-Modus an (siid 6 / piid 7), kein laufender Auftrag, Akku über 15 % (App und Tasshack sperren darunter). Hinweis anzeigen: Roboter auf die Zieletage in eine freie Fläche stellen, Station nicht bewegen.
2. **Start:** Clean & Map oder Schnellkartierung. Die Cloud verwirft dabei schon die alte Fahrspur (`_starts_mapping`).
3. **Während des Laufs:** Ansicht „Live Karte“. Die Raumnamen der gespeicherten Karte gehören nicht zur Live-Karte.
4. **Nach dem Lauf:** `rism.suw` aus dem neuesten I-Frame in Slot 0/1 lesen.
   * `suw` 5: Dialog „Neue Karte speichern?“ mit **Speichern** (`{"cw":5}`) und **Verwerfen** (`{"cw":0}`).
   * `suw` 6: Dialog „Limit erreicht“ mit **Ersetzen** (Karte aus Slot 9 wählen, `{"cw":1,"mapid":<id>}`, deutliche Warnung) und **Verwerfen**.
   * `ris` ungleich 2 ohne `suw`: temporäre Karte, **Speichern** über `hsm` mit `curid`.
5. **Erfolg prüfen:** nach 3 s `MAP_LIST` lesen und wiederholen, bis sich die `md5` ändert (die App versucht es bis zu zehnmal). Danach Slot 9 neu einlesen; die neue Karte muss als `mapstr`-Eintrag vorhanden sein.
6. **Danach:** Der Broker merkt sich die ID der gespeicherten Karte und muss sie neu lesen. Aktive Karte ist die neue; vor einer Reinigung auf einer anderen Etage ist `sm` nötig.

Was dafür fehlt: `suw` (und `rism`-Karten-ID) in `api/mapcheck` und im Zustand der Kartenansicht;
Nutzlasten `cw` 5/0/1 in `mapactions.py` mit Tests; Dialog und Abfrage der `md5` in `web.py`.
Die Aktion `save_map` sendet `hsm` und passt nur zur temporären Karte. Nicht belegt und vor dem
Bau zu klären: Verhalten bei `suw` 6, Rückfall auf die alte Karte nach `{"cw":0}`, und ob
Tasshack die zweite Karte ohne Neuladen der Integration übernimmt.

## 14. Wechselnde und verzögerte Karte in HA (MOVA Z60 Ultra Roller, 31.12.2026)

Gemessen am Diagnose-Log vom 28.12.2026 (14 Minuten, 68 Kartenanfragen) und nachgestellt mit dem
echten Kartencode von Tasshack v2.0.3 und v2.0.5 und einer künstlichen Karte mit 20 Räumen.

Der Roboter nummeriert seine Live-Frames mit einer laufenden Map-ID (gemessen: 1 und 4), die
gespeicherte Karte hat eine andere (15). Bis 0.13.1 bekam HA beides:

1. P-Frame des Roboters, vom Broker auf ID 15 umgeschrieben. HA kennt diese Karte nicht (mehr) und
   sendet `REQUEST_MAP`.
2. Antwort mit unserer aufbereiteten gespeicherten Karte (ID 15): keine Hindernisse, alle Räume mit
   ID über 6 als Wand. Das ist die Ansicht mit wenigen blauen Räumen.
3. Der Roboter lädt auf die Anfrage hin Slot 0/1 hoch (im Mittel 1 s nach der Anfrage von HA abgeholt).
   Dieser Frame ist vollständig (`ris` 2, `fsm` 1, `rism`, `ai_obstacle`), trägt aber ID 1.
   Das ist die bunte Ansicht.
4. Nächster P-Frame mit ID 15, weiter bei 1. Im Log alle 5 s.

P-Frames wurden also nie direkt angewendet; jede Positionsmeldung kostete eine Anfrage, zwei
vollständige Karten und zweimal komplettes Zeichnen. `rpur` = 1 hat dieselbe Wirkung auf unsere Karte,
ist aber nicht die einzige Ursache: Ohne `rpur` bliebe der Wechsel der Map-ID.

Jetzt gilt: Hat der Roboter einen vollständigen I-Frame der aktiven Karte hochgeladen, antwortet die
Cloud mit genau diesem und leitet die P-Frames unverändert weiter (`map_frame` mit `action: passed`).
Auch Frames einer anderen Etage (`curid` ungleich aktive Karte) gehen unverändert durch, solange der
Roboter dort arbeitet. Nur ohne brauchbaren I-Frame gilt weiter der Weg aus Abschnitt 11.

Annahme: Der Roboter sendet P-Frames von sich aus, ohne `REQUEST_MAP`. Dafür spricht, dass sie im Log
fest im Sekundenraster liegen. Bleiben sie aus, fordert Tasshack die Karte nach 15 s selbst an.

## 15. Fahrspur der Web-UI (01.01.2027)

- **Neue Aufgabe:** Die Spur beginnt neu, wenn TASK_STATUS (siid 4 / piid 7) von 0 auf 1, 2, 3, 4, 5, 20 oder 22 wechselt. Das folgt Tasshack v2.0.3 und gilt für App, HA, Zeitplan und Taste. Pausen behalten die Spur. Kennt der Server den vorigen Wert nach einem Neustart nicht, bleibt sie ebenfalls.
- **Art:** `S` im Pfad (`tr`) ist Saugen, `M` Wischen, `W` beides. Die Breite des Wischstrichs rechnet mit 350 mm Roboterdurchmesser (Annahme).
- **Fahrt ohne Reinigung:** Der Roboter meldet sie nicht in `tr`. Live-Frames ohne `tr` sammeln deshalb ihre Position. Beginnt danach ein neuer Strich (`S`/`M`/`W`), war es eine Fahrt, setzt `L`/`l` den alten fort, wird sie verworfen. Sie steht als `T` nur in `map_path_full.txt`, HA bekommt sie nicht.
- **Annahme:** Sprünge über 2 m zwischen zwei Positionen bleiben unverbunden.
