#!/bin/sh
# Switches the community Wi-Fi off, restores the guest Wi-Fi and removes every file.
R="${FREEWIFI_ROOT:-}"
bad=0
if [ -x "$R/usr/bin/freewifi" ] && [ -x "$R/etc/init.d/freewifi" ]; then
	"$R/usr/bin/freewifi" off || { echo "STOP: could not switch it off, files kept"; exit 1; }
fi
rm -f "$R"/etc/rc.d/S18freewifi "$R"/etc/rc.d/K90freewifi "$R/etc/init.d/freewifi" "$R/usr/bin/freewifi" /tmp/freewifi-guard.nft "$R/tmp/freewifi-wifi.log"
# sent and failed code messages are kept on purpose (owner's choice); only unsent ones go
rm -f "$R"/etc/spool/sms/outgoing/freewifi_*
rm -rf "$R/etc/freewifi" "$R/usr/lib/freewifi"
for f in /etc/freewifi /usr/lib/freewifi /usr/bin/freewifi /etc/init.d/freewifi; do
	[ ! -e "$R$f" ] || { echo "ERROR: still present: $f"; bad=1; }
done
[ $bad = 0 ] && echo "UNINSTALL OK (settings copy kept in /root/freewifi-backup)"
exit $bad
