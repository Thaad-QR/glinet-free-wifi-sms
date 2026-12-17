#!/bin/sh
cd "$(dirname "$0")" || exit 1
# The screen page patches one exact build of the Mudi screen dashboard (ref/dashboard.py).
# Without it the package installs the web page only.
if [ -f ref/dashboard.py ]; then python build_dashboard.py >/dev/null || exit 1; else rm -f dashboard.py; printf 'ORIG_MD5=\nNEW_MD5=\n' > versions.txt; fi
rm -rf package && mkdir package && cd package && { [ ! -f ../dashboard.py ] || cp ../dashboard.py .; } &&
cp ../versions.txt ../order.html ../panel_install.sh ../panel_uninstall.sh ../../files/freewifid.py ../../files/page.html ../../files/web/freewifi.lua ../../files/web/freewifi.json ../../files/web/freewifi.conf . &&
gzip -9 -n -c ../../files/web/freewifi.js > freewifi.js.gz && python -c "import sys;b=[f for f in sys.argv[1:] if b'\\r' in open(f,'rb').read()];print('CR in',b) if b else None;sys.exit(bool(b))" $(ls | grep -v '\.gz$') && sha256sum * | sed 's/ \*/  /' > SHA256SUMS && echo "PANEL PACKAGE OK"
