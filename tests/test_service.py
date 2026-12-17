import http.client, json, os, re, sys, tempfile, threading, time
from http.server import ThreadingHTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "files"))
sys.dont_write_bytecode = True
import freewifid as F

fails = 0
def ok(name, got, want):
    global fails
    good = got == want
    fails += not good
    print(("PASS " if good else "FAIL ") + name + ("" if good else ": %r / %r" % (got, want)))
def refused(fn, *a):
    try: fn(*a); return None
    except F.Refused as e: return str(e)

T = tempfile.mkdtemp()
F.SPOOL = os.path.join(T, "spool")
for d in ("outgoing", "sent", "failed"): os.makedirs(os.path.join(F.SPOOL, d))
CFG = json.load(open(os.path.join(os.path.dirname(F.__file__), "config.json")))
n = 0

class R(F.Router):
    """Real SMS files, fake openNDS."""
    def __init__(s): super().__init__(1); s.calls = []; s.kb = {}; s.up = True
    def mac(s, ip): return "aa:aa:aa:aa:aa:01"
    def open(s, m, ip, sec, kb):
        s.calls.append(("open", m, ip, sec, kb))
        if s.up: s.kb[m] = 0
        return s.up
    def guard(s): pass
    def names(s): return {"aa:aa:aa:aa:aa:01": "Phone"}
    def close(s, m, ip): s.calls.append(("close", m)); s.kb.pop(m, None)
    def used_kb(s): return s.kb
class Clock:
    t = time.mktime((2026, 12, 17, 12, 0, 0, 0, 0, -1))
    def __call__(s): return s.t
def new(**kw):
    global n; n += 1
    c = Clock(); return F.Service(dict(CFG, session_mb=10, **kw), R(), os.path.join(T, "s%d.json" % n), c, os.path.join(T, "p%d.json" % n)), c
def files(d): return sorted(os.listdir(os.path.join(F.SPOOL, d)))
def code():
    return re.search(r"code: (\d{6})", open(os.path.join(F.SPOOL, "outgoing", files("outgoing")[-1])).read()).group(1)
def clear():
    for d in ("outgoing", "sent", "failed"):
        for f in files(d): os.unlink(os.path.join(F.SPOOL, d, f))
def finish(folder):
    for f in files("outgoing"): os.replace(os.path.join(F.SPOOL, "outgoing", f), os.path.join(F.SPOOL, folder, f))
def mac(i): return "aa:aa:aa:aa:aa:%02x" % i

for good in ("55123456", "+974 5512 3456", "0097455123456", "٥٥١٢٣٤٥٦"): ok("phone " + ascii(good), F.normal_phone(good), "55123456")
for bad in ("5512345", "551234567", "44123456", "+96655123456", "", "55123456\nTo: 1", None): ok("refused %r" % bad, refused(F.normal_phone, bad), "bad_phone")

s, c = new(); s.send(mac(1), "55123456")
text = open(os.path.join(F.SPOOL, "outgoing", files("outgoing")[0]), newline="").read()
ok("sms file format", bool(re.fullmatch(r"To: \+97455123456\nAlphabet: UTF-8\nBus: cpu\nSlot: 1\nTo_TOA: international\n\nFree WiFi code: \d{6} \(valid 5 min\)", text)), True)
ok("code not stored on disk", code() in open(s.state_file).read(), False)
good = code(); wrong = "%06d" % ((int(good) + 1) % 10**6)
ok("second sms, same device", refused(s.send, mac(1), "66123456"), "sms_limit")
ok("second sms, same number", refused(s.send, mac(2), "55123456"), "sms_limit")
ok("code from another device", refused(s.verify, mac(2), good, "10.0.0.5"), "expired")
ok("wrong code", refused(s.verify, mac(1), wrong, "10.0.0.5"), "wrong_code")
finish("sent"); s.tick(); ok("sent sms kept", len(files("sent")), 1)
s.router.up = False; ok("firewall refuses", refused(s.verify, mac(1), good, "10.0.0.5"), "try_later"); s.router.up = True
s.verify(mac(1), good.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")), "10.0.0.5")
ok("session opened with limits", s.router.calls[-1], ("open", mac(1), "10.0.0.5", 1800, 10240)); ok("online", s.status(mac(1))["step"], "online")
ok("code works once", refused(s.verify, mac(1), good, "10.0.0.5"), "expired")
c.t += 29 * 60; s.tick(); ok("29 min: still open", s.status(mac(1))["step"], "online")
c.t += 61; s.tick(); ok("30 min: closed", s.router.calls[-1], ("close", mac(1))); ok("done today", s.status(mac(1))["step"], "done")
ok("no second session", refused(s.send, mac(1), "77123456"), "used_today")
again = F.Service(dict(CFG, session_mb=10), R(), s.state_file, c, s.public); ok("limits survive a reboot", refused(again.send, mac(1), "77123456"), "used_today")
c.t -= 86400; s.tick(); ok("clock back does not reset", refused(s.send, mac(1), "55123456"), "used_today")
c.t += 2 * 86400; s.tick(); ok("next day: numbers gone", "55123456" in open(s.state_file).read(), False); ok("next day: allowed", refused(s.send, mac(1), "55123456"), None); clear()

s, c = new(); s.send(mac(1), "55123456"); s.verify(mac(1), code(), "10.0.0.5"); s.router.kb = {mac(1): 10239}; s.tick(); ok("under 10 MB open", s.status(mac(1))["step"], "online")
s.router.kb = {mac(1): 10240}; s.tick(); ok("10 MB: closed", s.status(mac(1))["step"], "done"); clear()

s, c = new(); s.send(mac(1), "55123456"); good = code(); wrong = "%06d" % ((int(good) + 1) % 10**6)
ok("five wrong tries", [refused(s.verify, mac(1), wrong, "10.0.0.5") for _ in range(5)], ["wrong_code"] * 4 + ["too_many"]); ok("right code then refused", refused(s.verify, mac(1), good, "10.0.0.5"), "too_many"); clear()
s, c = new(); s.send(mac(1), "55123456"); c.t += 301; ok("code expires", refused(s.verify, mac(1), code(), "10.0.0.5"), "expired"); clear()
s, c = new(); s.send(mac(1), "55123456"); finish("failed"); s.tick(); ok("failed sms: may retry", refused(s.send, mac(1), "55123456"), None); ok("failed sms still counts in daily total", s.state["sms_total"], 2); clear()

s, c = new(); ok("15 sms a day", [refused(s.send, mac(i), "551234%02d" % i) for i in range(16)], [None] * 15 + ["full_today"]); ok("exactly 15 queued", len(files("outgoing")), 15); clear()
s, c = new(); out = []
th = [threading.Thread(target=lambda: out.append(refused(s.send, mac(1), "55123456"))) for _ in range(30)]; [t.start() for t in th]; [t.join() for t in th]
ok("30 clicks at once = 1 sms", (out.count(None), len(files("outgoing"))), (1, 1)); clear()
s, c = new(); c.t = time.mktime((2024, 1, 1, 12, 0, 0, 0, 0, -1)); ok("clock not set", refused(s.send, mac(1), "55123456"), "try_later")
s, c = new(); c.t = time.mktime((2026, 12, 17, 23, 50, 0, 0, 0, -1)); s.send(mac(1), "55123456"); s.verify(mac(1), code(), "10.0.0.5"); c.t += 15 * 60; s.tick(); ok("over midnight: open", s.status(mac(1))["step"], "online"); c.t += 16 * 60; s.tick(); ok("over midnight: closed on time", s.router.calls[-1], ("close", mac(1))); clear()

s, c = new(); s.send(mac(1), "55123456"); s.verify(mac(1), code(), "10.0.0.5"); c.t += 600; s.router.kb[mac(1)] = 4096; s.tick()
b = F.Service(dict(CFG, session_mb=10), R(), s.state_file, c, s.public); b.router.up = False; b.tick(); b.router.up = True; b.router.calls = []; b.tick(); b.tick()
ok("restart: reopened once, only what is left", b.router.calls, [("open", mac(1), "10.0.0.5", 1200, 6144)])
b.router.kb[mac(1)] = 6000; b.status(mac(1), "10.0.0.9"); b.tick(); ok("new address keeps the limits", b.router.calls[-1], ("open", mac(1), "10.0.0.9", 1200, 6144))
b.router.kb[mac(1)] = 6144; b.tick(); ok("10 MB over two parts: closed", b.status(mac(1))["step"], "done"); clear()
s, c = new(allow_only=["55123456"]); ok("test mode: others refused, no sms", (refused(s.send, mac(1), "66123456"), files("outgoing")), ("try_later", [])); ok("test mode: owner", refused(s.send, mac(1), "55123456"), None); clear()
s, c = new(keep_sms=False); s.send(mac(1), "55123456"); finish("sent"); s.tick(); ok("keep_sms off: deleted", files("sent"), []); clear()
s, c = new(); s.send(mac(1), "55123456"); s.tick(); pub = json.load(open(s.public)); ok("admin sees waiting visitor", (pub["visitors"][0]["phone"], pub["visitors"][0]["state"], pub["visitors"][0]["name"]), ("55123456", "waiting", "Phone"))
s.verify(mac(1), code(), "10.0.0.5"); s.router.kb[mac(1)] = 700; s.tick(); v = json.load(open(s.public))["visitors"][0]; ok("admin sees online visitor", (v["state"], v["phone"], v["kb"], v["left"], json.load(open(s.public))["online"]), ("online", "55123456", 700, 1800, 1))
c.t += 1801; s.tick(); v = json.load(open(s.public))["visitors"][0]; ok("admin sees finished visitor", (v["state"], v["kb"], v["why"]), ("done", 700, "time")); ok("status file private", oct(os.stat(s.public).st_mode)[-3:] if os.name != "nt" else "600", "600"); clear()
s, c = new(); s.state["day"] = "2031-01-01"; ok("bad future date recovers", refused(s.send, mac(1), "55123456"), None); clear()
r_ = F.Router(1); real = F.run; sent = []
F.run = lambda *a, text=None: (sent.append(text or a[-1]), (0, "table inet freewifi {\n\tquota q_aaaaaaaaaa01 {\n\t\tover 10 mbytes used 2 mbytes\n\t}\n\tquota q_aaaaaaaaaa02 {\n\t\tover 10 mbytes\n\t}\n}"))[1]
ok("reading data use", r_.used_kb(), {mac(1): 2048, mac(2): 0}); r_.open(mac(1), "10.0.0.5", 1800, 10240); ok("open is one transaction", sent[-1].count("\n"), 3); F.run = real

s, c = new(); srv = ThreadingHTTPServer(("127.0.0.1", 0), F.handler(s, b"page", "home:1")); threading.Thread(target=srv.serve_forever, daemon=True).start()
def ask(m, p, b=None, t="application/json", host="home:1"):
    h = http_client(); h.request(m, p, b, dict({"Content-Type": t} if b else {}, Host=host)); r = h.getresponse(); d = r.read(); h.close(); return r.status, d or r.getheader("Location")
def http_client(): return http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
ok("any address shows the page", ask("GET", "/../../etc/passwd")[1], b"page")
ok("other site leads here", ask("GET", "/generate_204", host="x.com"), (302, "http://home:1/"))
ok("bad body", ask("POST", "/api/send", "x" * 900)[0], 400); ok("list body", ask("POST", "/api/send", "[]")[0], 400); ok("form post from a site", ask("POST", "/api/send", "phone=55123456", "text/plain")[0], 400)
ok("send", json.loads(ask("POST", "/api/send", '{"phone":"55123456"}')[1])["step"], "code"); ok("verify", json.loads(ask("POST", "/api/verify", json.dumps({"code": code()}))[1])["step"], "online")
print("ALL PASSED" if not fails else "%d FAILED" % fails); sys.exit(bool(fails))
