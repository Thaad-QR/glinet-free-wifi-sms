#!/bin/sh
# Builds package/ with checksums from the files directly in files/
cd "$(dirname "$0")" || exit 1
rm -rf package && mkdir package || exit 1
for f in files/*; do [ -f "$f" ] && cp "$f" package/; done
cd package && python -c "import sys;b=[f for f in sys.argv[1:] if b'\\r' in open(f,'rb').read()];print('CR in',b) if b else None;sys.exit(bool(b))" * && sha256sum * | sed 's/ \*/  /' > SHA256SUMS && echo "PACKAGE OK"
