# APK-Analyse MOVA Home 1.6.9.651 (com.dreame.movahome)

Stand: 08.12.2026. Methode: statische Analyse (jadx 1.5.1 auf allen 10 `classes*.dex`, Auswertung von `assets/`, `res/`, Manifest und Netzwerk-Sicherheitskonfiguration). Es wurde nichts ausgeführt und nichts an Cloud oder Roboter gesendet. Keine Zugangsdaten oder Schlüssel der App sind in diesem Dokument enthalten.

## 0. Grenzen dieser Analyse

- Die hochgeladene APK ist der Basis-Split. Es fehlen `lib/*` (native Bibliotheken) und damit `libapp.so` (Flutter-AOT, Dart-Code). Alles, was die Flutter-Oberfläche selbst anspricht, ist hier nicht sichtbar. Nur die Java/Kotlin-Seite (OkHttp/Retrofit, React-Native-Bridge, Flutter-Bridges) ist vollständig lesbar. Mit `split_config.arm64_v8a.apk` (xapk/apks) ließe sich das nachholen, wie es FINDINGS.md Abschnitt 9 für die Dreame-App bereits getan hat.
- Die Gerätelogik (Karten bearbeiten, Räume, Modi) steckt nicht in der APK. Sie liegt in modellspezifischen Plugins, die zur Laufzeit geladen werden (Abschnitt 5).
- Alles mit „Annahme" ist nicht belegt.

## 1. Zusammenfassung

1. MOVA Home ist ein Rebranding der Dreame-Home-Codebasis (Paketnamen `com.dreame.*`, Pfade `/dreame-*`). Die API-Pfade sind identisch zu denen, die Dreame-local-ng schon nachbildet. Unterschiede: Hostdomain `mova-tech.com` statt `dreame.tech`, Header `Tenant-Id: 000002` statt `000000`.
2. Die App spricht ihre REST-API über `https://<region>.iot.mova-tech.com:13267`. Der Port 13267 passt zu `api_port` im Projekt. Die Region kommt aus dem gewählten Land (`country.movaHome.json`, z. B. Deutschland = `eu`).
3. Die App akzeptiert nur Zertifikate aus dem System-Trust-Store (Release-Build), spricht nur TLS 1.2 mit genau einer Cipher-Suite und prüft den Hostnamen. Ein eigenes Zertifikat für `eu.iot.mova-tech.com` wird ohne weitere Maßnahmen abgelehnt (Abschnitt 6).
4. Es gibt in dieser Version keinen belegten neuen Endpunkt für Kartenverwaltung auf REST-Ebene. Karten-Edits laufen wie bisher als Aktionen (siid 6) über `sendCommand` (Abschnitt 5).

## 2. Hosts und Umgebungen

| Zweck | Wert | Quelle |
|---|---|---|
| REST-API Produktion | `https://<region>.iot.mova-tech.com:13267`, Standard `cn`, Regionen `cn`, `eu`, `us`, `sg`, `ru`, `kr` | `a80.java`, `ls.java`, `country.movaHome.json` |
| Umgebungen (Entwickler) | `cn-dev…:30080` (http), `cn-uat…:13267`, `cn-pre…:13267` | `hj2.java` |
| App-MQTT | `ssl://app.mt.<region>.iot.mova-tech.com:19974` (dev: `devapp.mt…:31883`, test: `testapp.mt…`, uat: `uatapp.mt…`) | `a79.C()` |
| Gerät-MQTT (Projektwissen) | Port 19973, Host aus `bindDomain` (z. B. `10000.mt.eu.iot.…`) | api.py, FINDINGS.md |
| Regions-Umschreibung | Hosts, die `iot.mova-tech.com` enthalten, werden auf den aktuellen Basis-Host umgeschrieben | `om8.java` |
| Alexa-Endpunkte | immer `https://eu.iot.mova-tech.com:13267` | `me.java` |
| Alt-Domain | Gespeicherte Länderdaten mit `dreame.tech` werden auf `mova-tech.com` umgeschrieben | `ls.java` |
| Weitere | Zendesk, Tencent Karten/Video, Alibaba Cloud IoT (`aliiotcloud`, eigener Pfad), ucloudlink (`api.ucloudlink.com`, vermutlich eSIM/Roaming-SDK) | Strings, `assets/core-url-config-default.json` |

Folgerung für das Projekt: Die DNS-Einträge in HA-ALS-APP.md (`eu.iot.dreame.tech`, `*.mt.eu.iot.dreame.tech`) gelten für die Dreame-App. Für die MOVA-App müssen zusätzlich `eu.iot.mova-tech.com` und (falls die App MQTT selbst nutzt) `app.mt.eu.iot.mova-tech.com` auf den lokalen Server zeigen. Offen und zu prüfen: Welche Domain nutzt dein r9540h selbst? Das steht in `bindDomain` bzw. im DNS-Log des Roboters. Annahme: Da der Roboter bereits über deine lokale Cloud läuft, ist das schon geklärt, weil sonst die Umleitung nicht greifen würde. Bitte bestätigen.

## 3. Request-Header der App

Aus `tj3.java` (Interceptor aller REST-Aufrufe). Werte sind absichtlich nicht aufgeführt.

| Header | Inhalt |
|---|---|
| `Authorization: Basic …` | App-Client-Credentials, stammen aus einer nativen Bibliothek (`HackJniHelper`), hier nicht lesbar |
| `Dreame-Auth` | Access-Token aus `/dreame-auth/oauth/token` |
| `Tenant-Id` | `000002` (MOVA). Dreame-Home sendet `000000` |
| `p-tag` | AES-GCM-verschlüsselt: uid, Zeitstempel, Domain; plus Zeitstempel |
| `Dreame-RLC` | AES-GCM-verschlüsselt: Region, Geräte-/App-ID, Ländercode |
| `dreame-meta` | `cv=a_<Versionscode>` |
| `Dreame-Psd` | `new` |

Der lokale Server muss diese Header nicht prüfen. Wichtig: `Tenant-Id` 000002 ist ein Hinweis, dass Pfade mit Mandant (z. B. `iot/tmp/000000/…` in `api.py:file()`) bei MOVA auch `000002` heißen können. Die Datei-Route schneidet bisher nur `000000` ab. Vorschlag: beliebigen sechsstelligen Mandanten-Präfix tolerieren (Annahme, nicht belegt).

## 4. REST-Endpunkte (Java-Seite) und Abgleich mit Dreame-local-ng

Alle Pfade stammen aus Retrofit-Annotationen (`mb2.java` u. a.). Für Request-/Response-Felder liegen die DTO-Klassen im jadx-Export (nicht im Dokument).

Bereits in `api.py` nachgebildet: `/dreame-auth/oauth/token`, `/dreame-auth/oauth/refresh`, `iotuserbind/device/listV2`, `getDeviceListByHomeV2`, `device/info`, `iotstatus/devOTCInfo`, `iotstatus/props`, `iotstatus/getDeviceData`, `iotstatus/history`, `iotfile/getDownloadUrl`, `getOss1dDownloadUrl`, `/file-bridge/user/getDeiviceFile`, `/dreame-iot-com-{shard}/device/sendCommand`; dazu ein Catch-all für POST.

Neu bzw. abweichend in MOVA Home 1.6.9:

| Endpunkt | Methode | Bedeutung / Fundstelle | Status im Projekt |
|---|---|---|---|
| `/dreame-user-iot/iotuserbind/device/listV5` | POST | Geräteliste der aktuellen App (Body `DeviceListReq`). Die App nutzt V5, nicht V2 | fehlt (Catch-all liefert keine Geräte) |
| `/dreame-user-iot/iotmqttdomain/list` und `/v2/list` | **GET** (Query `region`) | MQTT-Domain für die Region. `api.py` kennt nur POST-Routen, GET läuft ins Leere | fehlt, relevant für App |
| `/dreame-user-iot/iotuserdata/getDeviceData` und `setDeviceData` | POST | Gerätedaten/Einstellungen in der Cloud. `api.py` hat nur `iotstatus/getDeviceData` | prüfen |
| `/dreame-user-iot/iotuserbind/device/info`, `rename`, `del`, `updateProperty` | POST | Geräteverwaltung | `info` vorhanden, Rest fehlt |
| `/dreame-user-iot/iotuserbind/pair`, `pair4ble`, `pairByNonce`, `pairQRKey`, `cloudDevBind`, `cloudDevBindV2` | POST | Kopplung neuer Geräte | nicht nötig für Betrieb |
| `/dreame-user-iot/iotuserbind/queryDevicePermit` | POST | Berechtigungsprüfung für Gerät (Freigaben) | fehlt |
| `/dreame-user-iot/iotuserbind/checkDeviceVersion`, `manualFirmwareUpdate` | POST | Firmware-Prüfung/-Update. Relevanz: Update-Auslösung vom lokalen Server unterdrücken | fehlt |
| `/dreame-user-iot/iotstatus/devOTCInfo`, `props`, `history` | POST | wie vorhanden | vorhanden |
| `/dreame-user-iot/token/rtc`, `token/rtm` | POST | Tokens für Video/Sprache (Agora-artig, Annahme) | nicht relevant für Z60 |
| `/dreame-user-iot/aliiotcloud/getUserDevice`, `mvDeviceRegion` | POST | Brücke zur Alibaba-IoT-Plattform (Alt-Geräte, Regionswechsel) | nicht relevant |
| `/dreame-iot-com-{host}/device/sendCommand` | POST | `{host}` = erster Label der `bindDomain` (z. B. `10000`). Body `{"did","id","data":{"from":"android","id":…,"method":"action","params":{"did","siid","aiid","in":[{"piid","value"}]}}}` (DTO `IoTBaseReq`/`IoTActionReq`) | vorhanden |
| `/dreame-iot-com-{host}/device/sendCommandV2` und `sendCommand_all` | POST | Weitere Sende-Varianten der RN-/Flutter-Bridge (`DeviceModule.java`). Nutzung durch Plugins möglich | fehlt, prüfen ob Plugins sie nutzen |
| `/dreame-user/v1/info`, `v1/privacy/agree`, `v2/register/sms` u. a. | GET/POST | Benutzerprofil/Anmeldung | Catch-all, ggf. ergänzen |
| `/dreame-auth/oauth/token`, `v2/oauth/sms`, `v2/oauth/social/*` | POST | Login (Passwort, SMS, Social) | Token vorhanden |
| `/dreame-product/public/products/by-pids`, `by-models`, `v1/productCategory/*`, `product-resource-config`, `smarthomeManual/list`, `products/{id}/connect-instructions` | GET | Produktkatalog und Ressourcen (Bilder, Anleitungen) | fehlt: App zeigt ohne Produktdaten ggf. leere Karten |
| `/dreame-product/upgrades/appplugin?model=…&appVer=…&os=…` | GET | **Modell-Plugin der Geräteoberfläche**, Download-Information (Abschnitt 5) | fehlt |
| `/dreame-product/public/common-plugin` | POST | Uniapp-/Common-Plugin-Version | fehlt |
| `/dreame-product/upgrades/sdk` | GET | SDK-Version | fehlt |
| `/dreame-messaging/user/device-messages`, `message-settings`, `share-messages…` | GET/PUT/DELETE | Nachrichtenzentrale, Geräte-Freigabe | optional |
| `/dreame-message-push/v1/message-record…`, `message-set` | GET/POST | Push-Nachrichten | optional |
| `/dreame-smarthome/alexaApp2App/*`, `aliIot/getAuthCodeV3`, `findUidAliRegion` | POST | Alexa-Verknüpfung | nicht relevant |
| `/dreame-resource/file/upload` | POST | Datei-Upload (Feedback/Logs) | nicht relevant |

Hinweis zur Vollständigkeit: In der Java-Seite finden sich 117 Retrofit-Annotationen, davon rund 50 für Zendesk/Sunshine (Support). Die Flutter-Oberfläche hat weitere Aufrufe (siehe Grenzen). Aus FINDINGS.md Abschnitt 9 sind bereits zusätzliche Pfade der Dreame-App bekannt (`iotuserbind/deviceLogPackage`, `dreame-system/appCommonUrl/queryUrlByCountryBatch`, `smarthome/{home,room,scene}`, `dreame-log/common/log/report`).

## 5. Karten, Räume, Geräteprotokoll

- Für Kartenverwaltung gibt es auf der Java-Seite **keinen** eigenen REST-Endpunkt. Die App-Logik für Geräte (Karte bearbeiten, Räume zusammenführen/teilen, mehrere Karten, Modi) liegt im modellspezifischen Plugin, das die App über `/dreame-product/upgrades/appplugin` lädt und im App-Speicher ablegt (Klassen `PluginInfoRepository`, `PluginAddWifiActivity`; React-Native/Flutter-Bridge `DeviceModule`, `UIModulePlugin`). Die Plugins senden Befehle über die Bridge an `/device/sendCommand(V2/_all)`.
- Daraus folgt: Um Raum-Löschen/Ausblenden und Multi-Map-Protokolle zu belegen, braucht es das **Plugin-Paket des r9540h** (JS/H5-Bundle), nicht weitere APK-Analyse. Wege dorthin: (a) den Download-Link aus der Antwort von `appplugin?model=mova.vacuum.r9540h` ermitteln und das Paket herunterladen (braucht gültigen App-Login/Token, also nur mit deinem Konto und deiner Zustimmung), (b) auf einem gerooteten Gerät aus dem App-Datenordner kopieren, (c) die App am lokalen Server nach Modellbedarf Plugin-Anfragen stellen lassen und mitloggen, welche Pfade sie abfragt.
- Der Parallel-Thread zu Multi-Map/Kartenslots kann dieses Plugin als Quelle verwenden. Es ist die wahrscheinlichste Stelle für `siid 6 / aiid 2`-Varianten.
- Upload-/Presigned-URL-Logik für Karten ist Sache des Roboters und der Cloud. In der APK gibt es nur den Download-Teil (`iotfile/getDownloadUrl`, signierte URLs). Der Upload-Teil (`_sync.gen_tmp_presigned_url`) liegt nicht in der App.
- Die Alibaba-IoT-Pfade (`aliIot`, `aliiotcloud`, Property-Aliase, `mtop.alibaba.aicloud.iot.*`) betreffen Alt-Geräte und die Alexa/Tmall-Anbindung, nicht den Z60.

## 6. App mit lokaler Cloud verbinden, ohne MOVA-Cloud

### Was die App technisch erzwingt

| Punkt | Befund | Quelle |
|---|---|---|
| Ziel-Host | `https://<region>.iot.mova-tech.com:13267`, Region aus Länderauswahl. Die Basis-URL steht in der Einstellung `net_base_url` | `a80.java` |
| Eigene URL eintragbar? | Nein. Der versteckte Dialog `switchAppEnv` bietet nur vier feste MOVA-Umgebungen (dev/uat/pre/pro) | `hj2.java`, `UIModulePlugin` |
| DNS | System-DNS (kein HTTPDNS in der Hauptstrecke; `ucloudlink`-SDK hat eigenes `dns`, betrifft nur dessen Hosts) | Greps `.dns(` |
| Proxy | System-Proxy wird **ignoriert**, außer ein verstecktes Debug-Flag `debug_http_proxy_enable` ist gesetzt | `nm3.java` |
| TLS | Nur TLS 1.2, nur `TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256` | `om3.java` |
| Trust | Release: nur System-Zertifikate. Benutzer-Zertifikate nur im `debug-overrides` (gilt nur bei debuggable Build) | `network_security_config.xml` |
| Pinning (Java-Ebene) | kein `CertificatePinner` im App-Client; eigener `HostnameVerifier` prüft CN/SAN gegen den Host, wird nach 5 Fehlern oder bei `UnknownHostException` umgangen | `ac2.java`, `m72.java`, `cb7.java` |
| Cleartext | Manifest `usesCleartextTraffic=true`, Config erlaubt Klartext nur für `127.0.0.1`, `protocol.mova-tech.com`, `zh.mova-tech.com`. Die API-Host nicht, also HTTPS nötig | Manifest, Config |
| Flutter-Ebene | Nicht prüfbar (`libapp.so` fehlt). In `flutter_assets/assets/cert/` liegen `cacert.pem` und `client.pem`, was auf eine eigene TLS-Konfiguration für MQTT hindeutet. Annahme: Dart-Zugriffe ignorieren zusätzlich Benutzer-CAs | Assets |

### Antwort: Wie kommt die App an die lokale Cloud?

Es sind drei Dinge nötig, weil die App die MOVA-Domain fest verwendet:

1. **DNS-Umleitung** im ROBO-/USER-LAN (AdGuard/Pi-hole/Router) für `eu.iot.mova-tech.com` auf die Adresse des Cloud-Ersatzes. Das Handy muss dieses DNS nutzen (WLAN-DNS, kein Private DNS/DoH im Handy, keine Mobilfunkdaten). Wegen der Regionsauswahl muss in der App als Land eines mit `eu` gewählt sein (z. B. Deutschland). Zusätzlich `app.mt.eu.iot.mova-tech.com` (MQTT der App) und alle Hosts, die die App bei Anmeldung/Plugin-Abruf noch abfragt (im DNS-Log beobachten).
2. **Vertrauenswürdiges Zertifikat** für `eu.iot.mova-tech.com`. Da ein Release-Build nur System-CAs akzeptiert, gibt es drei Wege, aufsteigend nach Aufwand:
   - a) Eigene CA als **System-CA** auf dem Handy installieren (nur mit Root, z. B. Magisk-Modul „Always Trust User Certs"). Der Server liefert ein Zertifikat dieser CA, Bedingungen: RSA-Schlüssel (wegen `ECDHE_RSA`), SAN `eu.iot.mova-tech.com`, TLS 1.2 aktiv.
   - b) **App-Kopie patchen**: `network_security_config.xml` so ändern, dass Benutzer-Zertifikate vertraut werden, neu signieren (apktool + apksigner) und diese Kopie statt der Original-App installieren. Nachteil: Signatur anders, Google-/Push-Funktionen ggf. gestört; Flutter-Teil bleibt davon möglicherweise unberührt.
   - c) Ohne Eingriff in die App ein **öffentlich vertrauenswürdiges Zertifikat** für den Hostnamen: nicht möglich, weil `mova-tech.com` nicht dir gehört.
3. **TLS-Anforderungen am Server**: HTTPS auf 13267, TLS 1.2 mit ECDHE-RSA-AES128-GCM-SHA256 erlaubt, Zertifikat mit passendem SAN. Hostname-Prüfung ist aktiv.

Datenschutz: Wenn DNS-Umleitung und Zertifikat stimmen, verlässt der App-Verkehr zur Geräteverwaltung das LAN nicht. Nicht ohne weiteres lokal umgeleitet sind Fremddienste, die die App zusätzlich ansprechen (Tracking/Analytics: Firebase, Bugly, Volcengine/AppLog, Zendesk, Tencent). Die lassen sich auf DNS-Ebene sperren (Blocklist); ob die App dann noch startet, ist ungeprüft. Eine strikte Sperre „keine Daten an MOVA/Dreame" erreichst du nur zusammen mit einer Firewall-Regel: Handy darf in diesem Setup nur den lokalen Server und das Internet nur für unkritische Ziele sehen. Die Anmeldung der App mit echtem MOVA-Konto sollte nicht erfolgen: Der lokale Server akzeptiert beliebige Zugangsdaten (siehe HA-ALS-APP.md), also ein Dummy-Konto verwenden.

Zweiter Weg ohne App-Umleitung: Die Home-Assistant-Integration (Tasshack) ersetzt die App im Alltag, wie es HA-ALS-APP.md beschreibt. Die App wird nur für Ersteinrichtung/Werksreset gebraucht, und das geht gegen die echte Cloud. Das ist die datensparsamere Variante.

### Was am Server vermutlich fehlt, bis die App funktioniert (Annahmen)

- GET `iotmqttdomain/list` und `v2/list` (Antwort mit der lokalen MQTT-Domain).
- `device/listV5` (Geräteliste) statt nur `listV2`.
- `Tenant-Id`-/Pfad-Toleranz für `000002`.
- Antworten für Produktkatalog/Plugin-Endpunkte. Ohne Plugin zeigt die App für den Roboter vermutlich keine Steuerseite. Das ist der größte Brocken: Das Modell-Plugin müsste lokal ausgeliefert werden (aus dem Paket der echten Cloud). Aufwand und Rechtslage sind zu klären.
- Ggf. MQTT-Broker für App-Clients (`app.mt…:19974`), falls die App darüber Status erwartet.

Das alles ist ungeprüft und müsste mit einer Mitschnitt-Sitzung (Server-Log mit `api_log_middleware`) bestätigt werden. Ich habe nichts davon ausprobiert und keinen Code geändert.

## 7. Weitere Auffälligkeiten

- Alle Geräte-Aktionen aus der App tragen `"from":"android"`. Der Roboter-Envelope aus FINDINGS.md nutzt `"from":"userIot"` für Cloud-Kommandos. Beides sollte der Roboter akzeptieren (Annahme).
- App abonniert Gerätemeldungen unter `/w/<did>/` (Will-Nachrichten) und `/status/…`. Das entspricht den im Projekt bekannten Topics.
- Version-/Plugin-Abfragen enthalten `appVer` und `os` als Query. Wer Plugins serverseitig ausliefert, kann damit Versionen steuern.
- ucloudlink-SDK (eSIM/Roaming) und Alibaba-Account-SDK sind eingebunden, haben aber keinen Bezug zum Z60.

## 8. Vorgeschlagene nächste Schritte (nur nach Rückfrage)

1. `split_config.arm64_v8a.apk` hochladen: dann `libapp.so` auswerten (Dart-Strings: Pfade, Host-Bildung, TLS-Kontext).
2. Server-Log der App-Anfragen sammeln (DNS-Umleitung + CA), um die tatsächliche Aufrufreihenfolge zu sehen.
3. Plugin-Paket für `mova.vacuum.r9540h` beschaffen und auf `siid 6`-Aktionen (Karten, Räume) durchsuchen. Das ist der direkteste Weg zu einem belegten Protokoll für Raum-Löschen/Ausblenden und Multi-Map.
4. Danach Routen in `api.py` ergänzen (GET `iotmqttdomain`, `listV5`, Tenant-Toleranz). Nur mit deinem Okay.

---

## 9. Ergänzung: Auswertung `libapp.so` (Flutter/Dart, `split_config.arm64_v8a.apk`)

Methode: Strings aus `libapp.so` (Dart-AOT, 17 MB) und den nativen Bibliotheken. Dart-AOT lässt sich ohne Spezialwerkzeug nicht dekompilieren, deshalb sind Aussagen zu Kontrollfluss (wann welcher Pfad genutzt wird) **Annahmen**. Pfade, Klassen- und Paketnamen sind belegt.

### 9.1 Was bestätigt wurde

- Die Flutter-Seite benutzt dieselben `/dreame-*`-Pfade wie die Java-Seite. Neue Pfade gegenüber Abschnitt 4: `iotuserbind/checkDeviceBind`, `device/sortedList`, `device/group/del`, `device/shareCheck`, `shareWithPermissions`, `sharedUserList`, `delShared`, `devicePermit`, `pairToken`, `blueTooth/checkDeviceVersion`, `dreame-system/appCommonUrl/queryUrlByCountryBatch`, `dreame-mqtt-log/appLog`, `dreame-log/common/log/report`, `dreame-third-video/tx/*` (Kamera, für den Z60 ohne Bedeutung), `dreame-user/v1/feedback/gen-upload-url`, `dreame-user-iot/userSettings/cardPageSwitch`, `userExper/*`, `userEvaluate/*`.
- Die Flutter-Seite kennt für die Geräteliste nur `device/listV5` und für die MQTT-Domain nur `iotmqttdomain/v2/list`. Eine Server-Emulation für die App braucht also genau diese beiden (die V2-Routen aus `api.py` reichen für die App nicht). `iotmqttdomain/v2/list` ist ein GET.
- Karten-/Raumverwaltung: In `libapp.so` stehen keine Karten-Endpunkte und keine Karten-Aktionen (`siid`/`aiid`/`piid` nur als generische Datenklassen). Die Geräteoberfläche wird als Plugin geladen: `_downloadPlugin`, `_downloadPluginAndResources`, `getCurrentPluginInfo`, `getLatestCommonPluginInfo`, Abfrage über `/dreame-product/upgrades/appplugin`. Damit bleibt Abschnitt 5 gültig: **die Protokolle für Karten stehen im Plugin-Paket, nicht in der App.**
- Befehle gehen über `/device/sendCommand` (mit `/dreame-iot-com-<host>`), wie bekannt.
- Request-Signatur: Ein `ParamsSignInterceptor` (Konfiguration `paramsSignUrls`) signiert Anfragen für bestimmte URLs. Der lokale Server muss die Signatur nicht prüfen. Welche URLs betroffen sind, ist aus den Strings nicht ersichtlich.
- Für HTTP nutzt Flutter `dio` mit Interceptoren (`url_interceptor`, `header_interceptor`, `token_interceptor`, `retry_request_interceptor`, `dns_error_interceptor`).

### 9.2 App-MQTT (wichtig für lokale Umleitung)

- Die Flutter-App verbindet sich **selbst per MQTT** (`DMMqttManager`, Paket `mqtt_client`, Domain aus `iotmqttdomain/v2/list`, Beispiel-Fallback `20000.mt.cn.iot.mova-tech.com:19974`). Ein reiner HTTPS-Ersatz reicht also nicht: Die App erwartet einen Broker auf Port 19974 (Region-Host `…mt.<region>.iot.mova-tech.com`) und abonniert Geräte-Topics (`/status/…`, `/w/<did>/`).
- Für TLS liegen in `flutter_assets/assets/cert/` `cacert.pem`, `client.pem`, `client.key` (dieselbe Dreame-PKI wie in FINDINGS.md Abschnitt 10). Dart-Strings `SecurityContext_UseCertificateChainBytes`, `UsePrivateKeyBytes`, `SetClientAuthoritiesBytes`, `TrustBuiltinRoots` zeigen, dass die App ein Client-Zertifikat vorlegt und Server-Zertifikate gegen die Systemwurzeln **und/oder** diese CA prüft (Annahme: für MQTT die Dreame-CA). Der lokale Broker, der den Roboter mit der Dreame-Kette bedient, könnte damit auch die App bedienen. Das ist nicht getestet.

### 9.3 DNS-over-HTTPS in der App (Risiko für die DNS-Umleitung)

- Die App enthält einen DoH-Client (`DnsOverHttps.cloudflare`, `.google`, `.aliCloud`; URLs `cloudflare-dns.com/dns-query`, `dns.alidns.com/resolve`) mit `DNSErrorInterceptor` ("DNS Error retry url") und `DMHttpsProxy dnsRequest`. Die Netzwerkdiagnose zeigt außerdem `httpDomainDns`, `mqttDomainDns`, `ednsClientSubnet`.
- Annahme: DoH ist ein **Fallback bei DNS-Fehlern** und für die Diagnose, nicht der Normalpfad. Wenn dein lokales DNS antwortet, sollte die App es nutzen. Das ist aus Strings nicht beweisbar. Falls die App trotz DNS-Umleitung bei der echten Cloud landet, ist DoH die erste Stelle zum Prüfen (Test: `cloudflare-dns.com`, `dns.alidns.com`, `dns.google` in der Firewall/DNS sperren und im Server-Log nachsehen).
- Zusätzlich bleibt jeder Dart-HTTP-Zugriff am Android-System-Trust-Store hängen (Annahme zur Dart-Standardkonfiguration, nicht in der APK belegt). Das Patchen der `network_security_config.xml` wirkt vermutlich nur für die Java-Seite, nicht für Dart. Für die Flutter-Seite wäre eine System-CA (Root/Magisk) der verlässlichere Weg.

### 9.4 Weitere Hosts in `libapp.so`

`app.mova-tech.com`, `app-d.dreame.tech`, `mova-common.mova-tech.com`, `oss.iot.mova-tech.com/pub/` (öffentliche Ressourcen), `cnbj2.fds.api.xiaomi.com/dreame-product/app/`, `wxmall.mova-tech.com` und Varianten (Shop), `gator.volces.com` (Tracking), `glocalme.com`, `http://cp.cloudflare.com/` (Konnektivitätstest). Nur der REST-Host und der MQTT-Host sind für den Betrieb nötig.

### 9.5 Native Bibliotheken

`libdreame-lib.so` enthält nur die JNI-Brücke `HackJniHelper` (liefert den Basic-Auth-Wert, nicht ausgelesen). Die anderen Netzwerk-Bibliotheken (`libiotmgr`, `libxnet`, `libNetHTProtect`) enthalten keine Dreame/MOVA-Hosts. Es gibt kein natives Pinning auf MOVA-Domains, das in Strings sichtbar wäre.

### 9.6 Konsequenzen und nächster Schritt

1. Für die App braucht der lokale Server zusätzlich zu den REST-Routen einen **MQTT-Listener auf 19974** (Region-Host) und `iotmqttdomain/v2/list` (GET) mit dessen Adresse.
2. Das beste Ziel für Karten/Raum-Protokolle bleibt das **Modell-Plugin** (`appplugin`-Antwort für `mova.vacuum.r9540h`). Die Antwort enthält eine Download-URL des Pakets. Ich kann das Paket nur analysieren, wenn du es mir gibst oder der lokale Server die Anfrage mitloggt und du die URL aus deinem eigenen Konto abrufst.
