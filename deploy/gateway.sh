#!/bin/sh
set -eu
nic_ics=$(ip -o -4 addr show | awk '$4 == "10.10.10.1/24" {print $2}')
nic_soc=$(ip -o -4 addr show | awk '$4 == "10.10.20.1/24" {print $2}')
test -n "$nic_ics" && test -n "$nic_soc"
iptables -P FORWARD DROP
iptables -F FORWARD
iptables -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A FORWARD -i "$nic_soc" -o "$nic_ics" -s 10.10.20.30 -d 10.10.10.10 -p tcp --dport 502 -j ACCEPT
cd /logs
exec zeek -i "$nic_ics" -C LogAscii::use_json=T
