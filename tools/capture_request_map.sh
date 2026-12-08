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
IFACE="${IFACE:-any}"
SECS="${1:-180}"
OUT="${OUT:-robo-$(date -u +%Y%m%dT%H%M%SZ).pcap}"
echo "Capture auf $IFACE fuer $SECS s -> $OUT (Roboter $ROBOT_IP)"
echo "Jetzt in der Dreame-UI 'Karte anfordern' druecken und die UTC-Zeit notieren:  date -u +%Y-%m-%dT%H:%M:%SZ"
# -s 0: ganze Pakete, kein DNS-Aufloesen; nur Verkehr des Roboters (DNS inklusive)
exec timeout "$SECS" tcpdump -i "$IFACE" -n -s 0 -w "$OUT" "host $ROBOT_IP"
