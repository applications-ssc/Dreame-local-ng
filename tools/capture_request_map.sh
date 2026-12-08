#!/bin/sh
# Schneidet den Verkehr des Roboters mit (fuer docs/CAPTURE-REQUEST-MAP.md).
# Als root auf einem Host AUSFUEHREN, der den Roboterverkehr sieht
# (Docker-Host im ROBO-LAN, Router/Switch mit Mirror-Port).
#
#   ROBOT_IP=192.168.10.50 IFACE=eth1 ./tools/capture_request_map.sh [Sekunden]
#
# Danach auswerten:
#   python3 tools/analyze_capture.py <datei> --robot $ROBOT_IP --local-ip <lan_ip> --marker <UTC-Zeit>
set -eu
: "${ROBOT_IP:?ROBOT_IP setzen (IP des Roboters)}"
# Nur eine echte IPv4-Adresse zulassen (kein Platzhalter wie 192.168.x.y, kein Hostname):
# sonst scheitert tcpdump mit "can't parse filter expression: syntax error".
case "$ROBOT_IP" in
  *[!0-9.]*|*..*|.*|*.|"") echo "ROBOT_IP='$ROBOT_IP' ist keine IPv4-Adresse (z. B. 192.168.10.50)" >&2; exit 2 ;;
esac
IFACE="${IFACE:-any}"
SECS="${1:-180}"
OUT="${OUT:-robo-$(date -u +%Y%m%dT%H%M%SZ).pcap}"
echo "Capture auf $IFACE fuer $SECS s -> $OUT (Roboter $ROBOT_IP)"
echo "Jetzt in der Dreame-UI 'Karte anfordern' druecken und die UTC-Zeit notieren:  date -u +%Y-%m-%dT%H:%M:%SZ"
# -s 0: ganze Pakete, kein DNS-Aufloesen; nur Verkehr des Roboters (DNS inklusive)
FILTER="host $ROBOT_IP"
echo "tcpdump-Filter: $FILTER"
exec timeout "$SECS" tcpdump -i "$IFACE" -n -s 0 -w "$OUT" "$FILTER"
