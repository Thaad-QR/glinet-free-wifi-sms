#!/bin/sh
# Installs the community Wi-Fi, switched OFF. Any failure removes it again.
#   sh install.sh --check   only tests, changes nothing
cd "$(dirname "$0")" || exit 1
R="${FREEWIFI_ROOT:-}"
no() { echo "STOP: $*"; exit 1; }
echo "== checks"
sha256sum -c SHA256SUMS >/dev/null || no "package files are damaged"
[ ! -e "$R/etc/freewifi" ] && [ ! -e "$R/usr/lib/freewifi" ] || no "already installed"
IP="$(uci -q get network.guest.ipaddr)"; DEV="$(uci -q get network.guest.device || echo br-guest)"
echo "$IP" | grep -qE '^[0-9.]+$' || no "guest network address not found"
PORT="$(sed -n 's/.*"port": *\([0-9]*\).*/\1/p' config.json)"
for w in guest2g guest5g; do uci -q get wireless.$w >/dev/null || no "guest Wi-Fi $w not found"; done
[ -d "$R/etc/spool/sms/outgoing" ] && [ -d "$R/etc/spool/sms/sent" ] || no "SMS folders are missing"
pgrep smsd >/dev/null || no "the SMS service is not running"
python3 -c 'import sys; compile(open(sys.argv[1], encoding="utf-8").read(), "x", "exec")' freewifid.py || no "the program does not compile"
netstat -ltn | grep -q ":$PORT " && no "port $PORT is in use"
sed -e "s/@DEV@/$DEV/g; s/@IP@/$IP/g; s/@PORT@/$PORT/g" freewifi.nft > /tmp/freewifi-guard.nft
nft -c -f /tmp/freewifi-guard.nft || no "this firewall does not accept the guard rules"
for o in flow_offloading flow_offloading_hw; do
	[ "$(uci -q get firewall.@defaults[0].$o)" != 1 ] || no "$o is on: guests would pass the limits"
done
echo "guest network: $DEV $IP, page port: $PORT"
echo "checks passed, nothing changed"
[ "$1" = "--check" ] && { rm -f /tmp/freewifi-guard.nft; exit 0; }

echo "== install"
ok=0
trap '[ $ok = 1 ] || { echo "FAILED, undoing"; sh ./uninstall.sh; }' EXIT
trap 'exit 1' INT TERM HUP
set -e
mkdir -p "$R/etc/freewifi" "$R/usr/lib/freewifi" "$R/root/freewifi-backup"
chmod 700 "$R/etc/freewifi" "$R/root/freewifi-backup"
cp -p "$R/etc/config/wireless" "$R/etc/config/firewall" "$R/root/freewifi-backup/"
cp /tmp/freewifi-guard.nft "$R/etc/freewifi/guard.nft"; rm -f /tmp/freewifi-guard.nft
cp config.json "$R/etc/freewifi/"
cp freewifid.py page.html uninstall.sh "$R/usr/lib/freewifi/"
cp freewifi "$R/usr/bin/freewifi"; chmod 755 "$R/usr/bin/freewifi"
cp freewifi.init "$R/etc/init.d/freewifi"; chmod 755 "$R/etc/init.d/freewifi"
ok=1
echo "INSTALL OK (switched off)"
