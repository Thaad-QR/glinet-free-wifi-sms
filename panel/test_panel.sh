#!/bin/bash
cd "$(dirname "$0")" && sh package.sh || exit 1
T=$(mktemp -d); export FREEWIFI_ROOT=$T/r FREEWIFI_WAIT=0; B=$T/bin; mkdir -p $B $T/r/{root/dashboard,www,etc/{freewifi,init.d,nginx/gl-conf.d},usr/{bin,lib/freewifi,lib/oui-httpd/rpc,share/oui/menu.d}}
cp ref/dashboard.py $T/r/root/dashboard/; printf '<html><head><title>x</title></head><body></body></html>\n' > $T/r/www/gl_home.html
echo '#!/bin/sh' > $T/r/usr/bin/freewifi; chmod +x $T/r/usr/bin/freewifi; echo old > $T/r/usr/lib/freewifi/freewifid.py; echo old > $T/r/usr/lib/freewifi/page.html
echo '{"ssid": "Free WiFi", "session_mb": 10, "allow_only": []}' > $T/r/etc/freewifi/config.json
for s in freewifi nginx citydash; do printf '#!/bin/bash\necho "%s $*" >> %s/log\n' $s $T > $T/r/etc/init.d/$s; chmod +x $T/r/etc/init.d/$s; done
printf '#!/bin/bash\nexit ${NGINX_BAD:-0}\n' > $B/nginx; printf '#!/bin/bash\nexit 0\n' > $B/lua; printf '#!/bin/bash\n[ -n "$DASH_BAD" ] && exit 1; exit 0\n' > $B/pgrep; printf '#!/bin/bash\nexec python "$@"\n' > $B/python3; chmod +x $B/*; export PATH=$B:$PATH
snap() { (cd $T/r && find . -type f | sort | xargs md5sum); }
F=0; ok() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1: [$2] / [$3]"; F=1; fi; }
O=$(snap)
ok "check" "$(sh package/panel_install.sh --check | tail -1)" "checks passed, nothing changed"; ok "check changes nothing" "$(snap)" "$O"
NGINX_BAD=1 sh package/panel_install.sh >/dev/null 2>&1; ok "nginx broken: nothing installed" "$(snap)" "$O"
DASH_BAD=1 sh package/panel_install.sh >/dev/null 2>&1; ok "screen fails: all undone" "$(snap | grep -v freewifi-backup)" "$O"
rm -rf $T/r/root/freewifi-backup; O=$(snap)
ok "install" "$(sh package/panel_install.sh | grep -c 'INSTALL OK')" 1
ok "menu script once" "$(grep -c freewifi-order $T/r/www/gl_home.html)" 1
ok "5 GB, other settings kept" "$(tr -d ' \r\n' < $T/r/etc/freewifi/config.json)" '{"ssid":"FreeWiFi","session_mb":5120,"allow_only":[]}'
ok "web files" "$(ls -1 $T/r/usr/share/freewifi/www/views/ $T/r/usr/lib/oui-httpd/rpc/ $T/r/usr/share/oui/menu.d/ | grep -v : | grep -c freewifi)" 3
ok "second install refused" "$(sh package/panel_install.sh | tail -1)" "STOP: the screen program is not the version this was built for"
ok "uninstall" "$(sh $T/r/root/freewifi-backup/panel/panel_uninstall.sh | tail -1)" "PANEL UNINSTALL OK"
ok "everything back" "$(snap | grep -v freewifi-backup)" "$O"
# a router without the screen dashboard: web page only
rm -rf $T/r/root/dashboard $T/r/root/freewifi-backup; : > $T/log; O=$(snap)
ok "no screen: install" "$(sh package/panel_install.sh | grep -c -e 'INSTALL OK' -e 'web page only')" 2
ok "no screen: citydash untouched" "$(grep -c citydash $T/log)" 0
ok "no screen: uninstall" "$(sh $T/r/root/freewifi-backup/panel/panel_uninstall.sh | tail -1)" "PANEL UNINSTALL OK"
ok "no screen: everything back" "$(snap | grep -v -e freewifi-backup -e ' ./log$')" "$(echo "$O" | grep -v ' ./log$')"
rm -rf $T; [ $F = 0 ] && echo "ALL PASSED"; exit $F
