#!/bin/sh
# Removes the Free WiFi admin and screen pages and puts back the saved originals.
cd "$(dirname "$0")" || exit 1
R="${FREEWIFI_ROOT:-}"
. ./versions.txt
DASH="$R/root/dashboard/dashboard.py"; HOME_HTML="$R/www/gl_home.html"; SAVE="$R/root/freewifi-backup/panel"
md5() { md5sum "$1" 2>/dev/null | cut -d' ' -f1; }
bad=0
if [ -f "$SAVE/dashboard.py.orig" ] && [ "$(md5 "$DASH")" != "$ORIG_MD5" ]; then
	if [ "$(md5 "$DASH")" = "$NEW_MD5" ] || [ "${FORCE:-0}" = 1 ]; then
		cat "$SAVE/dashboard.py.orig" > "$DASH"; echo "screen program restored"
		"$R/etc/init.d/citydash" restart || { echo "ERROR: citydash restart returned $?"; bad=1; }
	else echo "WARNING: the screen program changed after installation, left as it is"; bad=1; fi
fi
if grep -q freewifi-order "$HOME_HTML" 2>/dev/null; then
	awk '/<script id="freewifi-order">/{skip=1} !skip{print} skip&&/<\/script>/{skip=0}' "$HOME_HTML" > "$HOME_HTML.tmp" && cat "$HOME_HTML.tmp" > "$HOME_HTML"; rm -f "$HOME_HTML.tmp"
	grep -q freewifi-order "$HOME_HTML" && { echo "ERROR: menu order script still there"; bad=1; } || echo "menu order script removed"
fi
rm -f "$R/usr/lib/oui-httpd/rpc/freewifi" "$R/usr/share/oui/menu.d/freewifi.json" "$R/etc/nginx/gl-conf.d/freewifi.conf"
rm -rf "$R/usr/share/freewifi"
"$R/etc/init.d/nginx" restart || { echo "ERROR: nginx restart returned $?"; bad=1; }
if [ -f "$SAVE/freewifid.py" ] && [ -d "$R/usr/lib/freewifi" ]; then
	cp -p "$SAVE/freewifid.py" "$SAVE/page.html" "$R/usr/lib/freewifi/" && cp -p "$SAVE/config.json" "$R/etc/freewifi/config.json" && echo "visitor service settings restored"
	pgrep -f freewifid.py >/dev/null && "$R/etc/init.d/freewifi" restart
fi
[ $bad = 0 ] && echo "PANEL UNINSTALL OK"
exit $bad
