"""Page on this PC with a pretend router. /?lang=ar|en&step=..."""
import json, os, sys, tempfile
sys.dont_write_bytecode = True
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "files"); sys.path.insert(0, D)
import freewifid as F
from http.server import ThreadingHTTPServer
cfg = json.load(open(os.path.join(D, "config.json"))); page = open(os.path.join(D, "page.html"), encoding="utf-8").read()
for k in ("ssid", "session_minutes", "session_mb", "code_minutes"): page = page.replace("{{%s}}" % k, str(cfg[k]))
gb = cfg["session_mb"] >= 1024; n = cfg["session_mb"] // 1024 if gb else cfg["session_mb"]
page = page.replace("{{data_en}}", f"{n} GB" if gb else f"{n} MB").replace("{{data_ar}}", f"{n} جيجابايت" if gb else f"{n} ميجابايت")
class R(F.Router):
    def mac(s, ip): return "aa:aa:aa:aa:aa:01"
    def open(s, *a): return True
    def close(s, *a): pass
    def send_sms(s, phone, text): print(text, flush=True); return "x"
s = F.Service(cfg, R(1), os.path.join(tempfile.mkdtemp(), "s.json"))
if sys.argv[2] != "phone": s.send("aa:aa:aa:aa:aa:01", "55123456")
if sys.argv[2] == "online": s.pending["aa:aa:aa:aa:aa:01"]["hash"] = s._hash("aa:aa:aa:aa:aa:01", "123456"); s.verify("aa:aa:aa:aa:aa:01", "123456", "127.0.0.1")
ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), F.handler(s, page.encode())).serve_forever()
