#!/bin/sh
# Adds the Free WiFi admin page (web panel, under CLIENTS) and the screen page,
# and moves the visitor limit to the new config. Any failure undoes everything.
#   sh panel_install.sh --check   only tests, changes nothing
cd "$(dirname "$0")" || exit 1
R="${FREEWIFI_ROOT:-}"
. ./versions.txt
DASH="$R/root/dashboard/dashboard.py"; HOME_HTML="$R/www/gl_home.html"; SAVE="$R/root/freewifi-backup/panel"
md5() { md5sum "$1" 2>/dev/null | cut -d' ' -f1; }
no() { echo "STOP: $*"; exit 1; }
echo "== checks"
sha256sum -c SHA256SUMS >/dev/null || no "package files are damaged"
[ -x "$R/usr/bin/freewifi" ] || no "Free WiFi is not installed"
SCREEN=1
if [ -z "$ORIG_MD5" ] || [ ! -f dashboard.py ]; then SCREEN=0; echo "no screen page in this package, web page only"
elif [ ! -f "$DASH" ]; then SCREEN=0; echo "no screen dashboard on this router, web page only"
else [ "$(md5 "$DASH")" = "$ORIG_MD5" ] || no "the screen program is not the version this was built for"; fi
[ "$(grep -c '</head>' "$HOME_HTML")" = 1 ] || no "the web panel page is not as expected"
grep -q freewifi-order "$HOME_HTML" && no "the menu order script is already there"
for f in /usr/lib/oui-httpd/rpc/freewifi /usr/share/oui/menu.d/freewifi.json /etc/nginx/gl-conf.d/freewifi.conf /usr/share/freewifi; do
	[ ! -e "$R$f" ] || no "already present: $f"
done
python3 -c 'import sys; [compile(open(f, encoding="utf-8").read(), f, "exec") for f in sys.argv[1:]]' freewifid.py $([ $SCREEN = 1 ] && echo dashboard.py) || no "a program does not compile"
lua -e 'assert(loadfile("freewifi.lua"))' || no "the web backend has a syntax error"
nginx -t 2>/dev/null || no "nginx configuration is already invalid"
echo "checks passed, nothing changed"
[ "$1" = "--check" ] && exit 0

echo "== install"
ok=0
trap '[ $ok = 1 ] || { echo "FAILED, undoing"; sh ./panel_uninstall.sh; }' EXIT
trap 'exit 1' INT TERM HUP
set -e
mkdir -p "$SAVE"; chmod 700 "$SAVE"
[ $SCREEN = 1 ] && cp -p "$DASH" "$SAVE/dashboard.py.orig"
cp -p "$HOME_HTML" "$SAVE/gl_home.html.orig"
cp -p "$R/usr/lib/freewifi/freewifid.py" "$R/usr/lib/freewifi/page.html" "$R/etc/freewifi/config.json" "$SAVE/"
cp versions.txt panel_uninstall.sh "$SAVE/"
# visitor service: new program, page and the 5 GB limit (other settings kept)
cp freewifid.py page.html "$R/usr/lib/freewifi/"
python3 -c 'import json,sys; p=sys.argv[1]; c=json.load(open(p)); c["session_mb"]=5120; json.dump(c, open(p,"w"), indent=2)' "$R/etc/freewifi/config.json"
"$R/etc/init.d/freewifi" restart
# web panel page
mkdir -p "$R/usr/share/freewifi/www/views"
cp freewifi.js.gz "$R/usr/share/freewifi/www/views/gl-sdk4-ui-freewifi.common.js.gz"
cp freewifi.lua "$R/usr/lib/oui-httpd/rpc/freewifi"
cp freewifi.json "$R/usr/share/oui/menu.d/freewifi.json"
cp freewifi.conf "$R/etc/nginx/gl-conf.d/freewifi.conf"
nginx -t
"$R/etc/init.d/nginx" restart
# keep the page right under CLIENTS: the NAS / Proxmox / ZimaBoard links follow it
awk -v f=order.html 'index($0,"</head>"){while((getline l < f)>0) printf "%s\n", l} {print}' "$HOME_HTML" > "$HOME_HTML.tmp"
cat "$HOME_HTML.tmp" > "$HOME_HTML"; rm -f "$HOME_HTML.tmp"
grep -q freewifi-order "$HOME_HTML"
# screen page
if [ $SCREEN = 1 ]; then
	cat dashboard.py > "$DASH"
	[ "$(md5 "$DASH")" = "$NEW_MD5" ]
	"$R/etc/init.d/citydash" restart
	sleep "${FREEWIFI_WAIT:-12}"
	pgrep -f /root/dashboard/dashboard.py >/dev/null || { echo "the screen program did not start"; exit 1; }
fi
ok=1
echo "INSTALL OK"
echo "to remove the two pages: sh $SAVE/panel_uninstall.sh"
