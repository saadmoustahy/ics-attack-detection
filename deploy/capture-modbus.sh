#!/bin/sh
set -eu
interface=$(ip -o -4 addr show | awk '$4 == "10.10.10.1/24" {print $2}')
test -n "$interface"

capture=$(mktemp --suffix=.pcap /logs/modbus-XXXXXX)
trap 'rm -f "$capture"' EXIT
timeout --preserve-status --signal=INT --kill-after=3s 12s \
    tcpdump -i "$interface" -p -n -s 0 -c 250 -Z root -w "$capture" \
    'tcp port 502 and host 10.10.10.10 and host 10.10.20.30'
if [ "$(wc -c < "$capture")" -le 24 ]; then
    echo 'Aucun échange Modbus entre la station et l’IHM.' >&2
    exit 1
fi
trap - EXIT
printf '%s\n' "$capture"
