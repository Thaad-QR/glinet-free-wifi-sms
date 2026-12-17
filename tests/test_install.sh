#!/bin/bash
# install / on / off / uninstall against a pretend router; nft itself is NOT tested here
cd "$(dirname "$0")/.." && sh package.sh || exit 1
T=$(mktemp -d); export FREEWIFI_ROOT=$T/root STUB=$T; B=$T/bin; mkdir -p $B $T/root/tmp $T/root/{etc/{config,init.d,rc.d,spool/sms/{outgoing,sent,failed}},usr/{bin,lib},root}
cat > $B/uci <<'PY'
#!/usr/bin/env python
import json,os,sys
p=os.path.join(os.environ["STUB"],"uci.json"); d=json.load(open(p)); a=[x for x in sys.argv[1:] if x!="-q"]; rc=0
if a[0]=="get":
    k=a[1]
    if k in d: print(d[k]); sys.exit(0)
    sys.exit(0 if any(x.startswith(k+".") for x in d) else 1)
def do(c,rest):
    global rc
    if c=="set": k,v=rest.split("=",1); d[k]=v[1:-1].replace("'\\''","'") if v[:1]=="'" else v
    elif c=="delete":
        ks=[x for x in d if x==rest or x.startswith(rest+".")]; rc=0 if ks else 1
        for k in ks: del d[k]
if a[0]=="batch":
    for l in sys.stdin.read().splitlines():
        if l.strip(): c,_,r=l.strip().partition(" "); do(c,r)
else: do(a[0]," ".join(a[1:]))
json.dump(d,open(p,"w"))
PY
cat > $B/nft <<'SH'
#!/bin/bash
echo "nft $*" >> $STUB/log
case "$*" in "-c -f"*) exit ${NFT_BAD:-0};; "list "*) [ -e $STUB/table ] || exit 1;; "delete table"*) rm $STUB/table;; esac
SH
echo -e '#!/bin/bash\necho "wifi $*" >> $STUB/log; echo "sh: ax: unknown operand"; exit 1' > $B/wifi
cat > $B/iwinfo <<'SH'
#!/bin/bash
[ -n "$WIFI_BAD" ] && exit 1
[ "$(uci get wireless.guest2g.disabled)" = 0 ] && echo "$1 ESSID: \"$(uci get wireless.guest2g.ssid)\""
SH
cat > $B/ubus <<'SH'
#!/bin/bash
echo "ubus $*" >> $STUB/log
SH
cat > $B/ip <<'SH'
#!/bin/bash
[ -n "$NET_BAD" ] || [ "$(uci get network.guest.disabled)" = 1 ] || echo "    inet 10.20.10.20/24 brd x"
SH
echo -e '#!/bin/bash\n:' > $B/sleep
echo -e '#!/bin/bash\nexit 0' > $B/pgrep; echo -e '#!/bin/bash\necho tcp 0.0.0.0:80' > $B/netstat; echo -e '#!/bin/bash\nexec python "$@"' > $B/python3
cat > $T/root/etc/init.d/firewall <<'SH'
#!/bin/bash
echo "firewall $*" >> $STUB/log
SH
chmod +x $B/* $T/root/etc/init.d/firewall; export PATH=$B:$PATH
cat > $T/uci.json <<'J'
{"network.guest.ipaddr":"10.20.10.20","network.guest.device":"br-guest","network.guest.disabled":"1","wireless.guest2g.ssid":"GL-E5800-Guest's","wireless.guest2g.encryption":"sae-mixed","wireless.guest2g.key":"old pass'1","wireless.guest2g.disabled":"1","wireless.guest2g.ifname":"wlan3","wireless.guest5g.ifname":"wlan4","wireless.guest5g.ssid":"GL-5G","wireless.guest5g.encryption":"psk2","wireless.guest5g.key":"k","wireless.guest5g.disabled":"1","wireless.guest5g.isolate":"1"}
J
echo w > $T/root/etc/config/wireless; echo f > $T/root/etc/config/firewall
norm() { python -c 'import json,sys;print(sorted(json.load(open(sys.argv[1])).items()))' "$(cygpath -m $T/uci.json)"; }
val() { python -c 'import json,sys;print(json.load(open(sys.argv[1])).get(sys.argv[2]))' "$(cygpath -m $T/uci.json)" $1; }
tree() { (cd $T/root && find . -path ./root -prune -o -print | sort); }
F=0; ok() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1: [$2] / [$3]"; F=1; fi; }
fakeinit() { printf '#!/bin/bash\necho "freewifi $*" >> $STUB/log\ncase $1 in restart) [ -n "$GUARD_BAD" ] || touch $STUB/table;; esac\n' > $T/root/etc/init.d/freewifi; }
W=$T/root/usr/bin/freewifi; O=$(norm); O2=$(tree)
ok "check passes" "$(sh package/install.sh --check | tail -1)" "checks passed, nothing changed"; ok "check changes nothing" "$(norm)$(tree)" "$O$O2"
NFT_BAD=1 sh package/install.sh >/dev/null; ok "rules refused: nothing installed" "$(tree)" "$O2"
ok "install" "$(sh package/install.sh | tail -1)" "INSTALL OK (switched off)"; ok "install leaves settings alone" "$(norm)" "$O"
ok "guard filled in" "$(grep -c @ $T/root/etc/freewifi/guard.nft)/$(grep -cE '@(DEV|IP|PORT)@' $T/root/etc/freewifi/guard.nft)" "4/0"
ok "second install refused" "$(sh package/install.sh 2>&1 | tail -1)" "STOP: already installed"
fakeinit; sh $W test 1234 >/dev/null; ok "bad test number" "$(norm)" "$O"
ok "test on" "$(sh $W test 55123456 | tail -1)" ON; ok "only owner" "$(grep -c 55123456 $T/root/etc/freewifi/config.json)" 1
ok "open network" "$(val wireless.guest2g.ssid)/$(val wireless.guest2g.encryption)/$(val wireless.guest5g.disabled)/$(val firewall.freewifi.dest_port)" "Free WiFi/none/0/8088"
ok "on for all" "$(sh $W on | tail -1)" ON; ok "number removed" "$(grep -c 55123456 $T/root/etc/freewifi/config.json)" 0
ok "off" "$(sh $W off | tail -1)" OFF; ok "settings back exactly" "$(norm)" "$O"; ok "guard removed" "$([ -e $T/table ] && echo yes)" ""
ok "guest network off again" "$(val network.guest.disabled)" 1
NET_BAD=1 sh $W on >/dev/null; ok "guest network did not start: settings back" "$(norm)" "$O"
GUARD_BAD=1 sh $W on >/dev/null; ok "no guard: never opened" "$(norm)" "$O"
WIFI_BAD=1 sh $W on >/dev/null; sh $W off >/dev/null; ok "Wi-Fi reload failed: settings back" "$(norm)" "$O"
sh $W on >/dev/null; ok "uninstall while on" "$(sh package/uninstall.sh | tail -1 | cut -c1-12)" "UNINSTALL OK"; ok "everything back" "$(norm)$(tree)" "$O$O2"
rm -rf $T; [ $F = 0 ] && echo "ALL PASSED"; exit $F
