#!/usr/bin/env python3
"""Community Wi-Fi: phone number -> SMS code -> limited internet session.

freewifi.nft blocks every guest and sends them to this page; this program only adds
a guest to the "open" list. If it stops, nobody new gets in and the kernel still ends
running sessions. The guest is always identified by the address of the connection
itself, never by anything the browser claims.
"""
import hashlib, hmac, json, os, re, secrets, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
SPOOL = "/etc/spool/sms"
CONF = "/etc/freewifi"
STATE = CONF + "/state.json"
PUBLIC = "/tmp/freewifi/status.json"     # for the admin page and the screen; RAM only
TABLE = "inet freewifi"
UNIT = {"bytes": 1, "kbytes": 1024, "mbytes": 1024 ** 2, "gbytes": 1024 ** 3}
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


class Refused(Exception):
    """Carries the message key that the page translates."""


def normal_phone(text):
    """Qatar mobile, 8 digits (3/5/6/7...). Landlines cannot get an SMS."""
    n = re.sub(r"[\s\-()]", "", str(text).translate(DIGITS))
    n = re.sub(r"^(\+974|00974)", "", n)
    if not re.fullmatch(r"[3567]\d{7}", n):
        raise Refused("bad_phone")
    return n


def run(*cmd, text=None):
    try:
        p = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=10)
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


class Router:
    """Everything that touches the Mudi itself."""

    def __init__(self, slot):
        self.slot = slot

    def mac(self, ip):
        m = re.search(r"lladdr ([0-9a-f:]{17})", run("ip", "neigh", "show", ip)[1].lower())
        return m.group(1) if m else None

    def open(self, mac, ip, seconds, kb):
        """One transaction: the time limit and the data limit live in the kernel."""
        self.close(mac, ip)
        q = "q_" + mac.replace(":", "")
        return run("nft", "-f", "-", text=(
            "add quota %s %s { over %d kbytes }\n"
            "add element %s quota_of { %s : \"%s\" }\n"
            "add element %s open { %s . %s timeout %ds }\n"
            % (TABLE, q, kb, TABLE, ip, q, TABLE, mac, ip, seconds)))[0] == 0

    def close(self, mac, ip):
        # separate calls: each part may already be gone
        for what in ("element %s open { %s . %s }" % (TABLE, mac, ip),
                     "element %s quota_of { %s }" % (TABLE, ip),
                     "quota %s q_%s" % (TABLE, mac.replace(":", ""))):
            run("nft", "delete " + what)

    def used_kb(self):
        """{mac: kB used in this session, both directions}; None when nft fails"""
        status, text = run("nft", "list quotas table " + TABLE)
        if status:
            return None
        out = {}
        for m in re.finditer(r"quota q_([0-9a-f]{12}) \{\s*over \d+ \w+(?: used (\d+) (\w+))?", text):
            mac = ":".join(re.findall("..", m.group(1)))
            out[mac] = int(m.group(2) or 0) * UNIT.get(m.group(3), 1) // 1024
        return out

    def names(self):
        """{mac: device name} from the DHCP leases"""
        out = {}
        try:
            for line in open("/tmp/dhcp.leases"):
                f = line.split()
                if len(f) >= 4 and f[3] != "*":
                    out[f[1].lower()] = f[3]
        except OSError:
            pass
        return out

    def guard(self):
        """Put the blocking table back if something removed it."""
        if run("nft", "list chain %s forward" % TABLE)[0]:
            run("/etc/init.d/freewifi", "guard")

    def send_sms(self, phone, text):
        """Queue one SMS in the same format as the router's own sendsms tool."""
        name = "freewifi_" + secrets.token_hex(6)
        tmp = os.path.join("/tmp" if os.path.isdir("/tmp") else SPOOL, name)
        try:
            with open(tmp, "w", newline="\n") as f:
                f.write("To: +974%s\nAlphabet: UTF-8\nBus: cpu\nSlot: %d\nTo_TOA: international\n\n%s"
                        % (phone, self.slot, text))
            os.chmod(tmp, 0o660)
            # smsd must never see a half-written file: copy to a dotted name, then rename
            hidden = os.path.join(SPOOL, "outgoing", "." + name)
            with open(tmp) as a, open(hidden, "w", newline="\n") as b:
                b.write(a.read())
            os.chmod(hidden, 0o660)
            os.replace(hidden, os.path.join(SPOOL, "outgoing", name))
            return name
        except OSError:
            return None
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def sms_result(self, name):
        for folder, result in (("sent", "sent"), ("failed", "failed")):
            if os.path.exists(os.path.join(SPOOL, folder, name)):
                return result
        return "waiting"

    def forget_sms(self, name):
        """The router would otherwise keep the number and the code for ever."""
        for folder in ("sent", "failed"):
            try:
                os.unlink(os.path.join(SPOOL, folder, name))
            except OSError:
                pass


class Service:
    def __init__(self, cfg, router, state_file=STATE, now=time.time, public=PUBLIC):
        self.cfg, self.router, self.state_file, self.now, self.public = cfg, router, state_file, now, public
        self.lock = threading.RLock()
        self.pending = {}   # mac -> code waiting to be typed; memory only
        self.key = secrets.token_bytes(32)
        self.state = self._fresh()
        try:
            with open(state_file) as f:
                self.state.update(json.load(f))
        except (OSError, ValueError):
            pass
        self._new_day()

    # --- daily counters ---------------------------------------------------
    def _today(self):
        return time.strftime("%Y-%m-%d", time.localtime(self.now()))

    def _fresh(self):
        return {"day": self._today(), "sms_total": 0, "phones": {}, "devices": {}}

    def _new_day(self):
        """Delete yesterday's numbers. A clock that jumps back must not reset limits."""
        tomorrow = time.strftime("%Y-%m-%d", time.localtime(self.now() + 86400))
        if self._today() > self.state["day"] or self.state["day"] > tomorrow:
            running = {m: d for m, d in self.state["devices"].items() if d.get("until", 0) > self.now()}
            self.state = self._fresh()
            # a session that runs over midnight still has to end on time
            self.state["devices"] = {m: dict(d, sms=0, sessions=0) for m, d in running.items()}
            self._save()

    def _save(self):
        os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
        tmp = self.state_file + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.state, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.state_file)

    def _row(self, kind, key):
        return self.state[kind].setdefault(key, {"sms": 0, "sessions": 0})

    def _hash(self, mac, code):
        return hmac.new(self.key, (mac + code).encode(), hashlib.sha256).digest()

    # --- what a guest can do ----------------------------------------------
    def _reopen(self, mac, d):
        """After a reboot, a firewall restart or a new address: only what is left."""
        left = int(d["until"] - self.now())
        d["base"] = d.get("kb", 0)
        room = self.cfg["session_mb"] * 1024 - d["base"]
        return left > 0 and room > 0 and self.router.open(mac, d["ip"], left, room)

    def status(self, mac, ip=None):
        with self.lock:
            self._new_day()
            d = self.state["devices"].get(mac, {})
            left = d.get("until", 0) - self.now()
            if left > 0:
                if ip and ip != d["ip"]:
                    self.router.close(mac, d["ip"])
                    d["ip"] = ip
                    self._reopen(mac, d)
                    self._save()
                return {"step": "online", "seconds": int(left)}
            p = self.pending.get(mac)
            if p and p["expires"] > self.now():
                return {"step": "code", "seconds": int(p["expires"] - self.now()),
                        "phone": "****" + p["phone"][-4:]}
            if self.state["devices"].get(mac, {}).get("sessions", 0) >= self.cfg["sessions_per_day"]:
                return {"step": "done"}
            return {"step": "phone"}

    def send(self, mac, phone):
        phone = normal_phone(phone)
        if self.cfg.get("allow_only") and phone not in self.cfg["allow_only"]:
            raise Refused("try_later")      # test mode
        with self.lock:
            self._new_day()
            if time.localtime(self.now()).tm_year < 2026:
                raise Refused("try_later")       # clock not set yet after a reboot
            who = (self.state["phones"].get(phone, {}), self.state["devices"].get(mac, {}))
            if any(r.get("sessions", 0) >= self.cfg["sessions_per_day"] for r in who):
                raise Refused("used_today")
            if any(r.get("sms", 0) >= self.cfg["sms_per_person_per_day"] for r in who):
                raise Refused("sms_limit")
            if self.state["sms_total"] >= self.cfg["sms_total_per_day"]:
                raise Refused("full_today")
            # count first and save: a crash may cost a guest a code, never the owner money
            self.state["sms_total"] += 1
            self._row("phones", phone)["sms"] += 1
            self._row("devices", mac)["sms"] += 1
            self._save()
            code = "%06d" % secrets.randbelow(10 ** 6)
            name = self.router.send_sms(phone, "%s code: %s (valid %d min)"
                                        % (self.cfg["ssid"], code, self.cfg["code_minutes"]))
            if not name:
                self._refund(phone, mac, True)
                raise Refused("sms_failed")
            self.pending[mac] = {"phone": phone, "hash": self._hash(mac, code), "sms": name,
                                 "tries": 0, "expires": self.now() + self.cfg["code_minutes"] * 60}

    def _refund(self, phone, mac, never_sent=False):
        """No SMS arrived through our fault: let the guest try again."""
        for kind, key in (("phones", phone), ("devices", mac)):
            row = self._row(kind, key)
            row["sms"] = max(0, row["sms"] - 1)
        if never_sent:
            self.state["sms_total"] = max(0, self.state["sms_total"] - 1)
        self._save()

    def verify(self, mac, code, ip):
        code = str(code).translate(DIGITS).strip()
        with self.lock:
            self._new_day()
            p = self.pending.get(mac)
            if not p or p["expires"] <= self.now():
                raise Refused("expired")
            if p["tries"] >= self.cfg["code_tries"]:
                raise Refused("too_many")
            p["tries"] += 1
            if not hmac.compare_digest(p["hash"], self._hash(mac, code)):
                raise Refused("too_many" if p["tries"] >= self.cfg["code_tries"] else "wrong_code")
            # the same number may have been used by another device in the meantime
            if self._row("phones", p["phone"])["sessions"] >= self.cfg["sessions_per_day"]:
                raise Refused("used_today")
            if not self.router.open(mac, ip, self.cfg["session_minutes"] * 60, self.cfg["session_mb"] * 1024):
                p["tries"] -= 1
                raise Refused("try_later")
            self._row("phones", p["phone"])["sessions"] += 1
            row = self._row("devices", mac)
            row["sessions"] += 1
            row.update(until=self.now() + self.cfg["session_minutes"] * 60, ip=ip, kb=0, base=0,
                       phone=p["phone"], started=self.now())
            self._forget(mac)
            self._save()

    def _forget(self, mac):
        p = self.pending.pop(mac, None)
        if p and p.get("sms") and not self.cfg.get("keep_sms"):
            self.router.forget_sms(p["sms"])

    # --- housekeeping, every few seconds ------------------------------------
    def tick(self):
        with self.lock:
            self._new_day()
            for mac, p in list(self.pending.items()):
                if p["sms"]:
                    result = self.router.sms_result(p["sms"])
                    if result == "failed":
                        self._forget(mac)
                        self._refund(p["phone"], mac)
                        continue
                    if result == "sent":
                        if not self.cfg.get("keep_sms"):
                            self.router.forget_sms(p["sms"])
                        p["sms"] = None
                if p["expires"] + 60 <= self.now():
                    self._forget(mac)
            self.router.guard()
            used, limit = self.router.used_kb(), self.cfg["session_mb"] * 1024
            changed = False
            for mac, d in self.state["devices"].items():
                if not d.get("until"):
                    continue
                if used is not None and mac in used:
                    kb = d.get("base", 0) + used[mac]
                    changed |= kb // 1024 != d.get("kb", 0) // 1024     # save once per MB
                    d["kb"] = kb
                if d["until"] <= self.now() or d.get("kb", 0) >= limit:
                    why = "time" if d["until"] <= self.now() else "data"
                    # no number and only half the device address in the log
                    print("session closed: %s, %d kB, device %s" % (why, d.get("kb", 0), mac[:8]),
                          file=sys.stderr, flush=True)
                    self.router.close(mac, d["ip"])
                    d["used"], d["ended"], d["why"] = d.get("kb", 0), self.now(), why
                    for k in ("until", "ip", "kb", "base"):
                        d.pop(k, None)
                    changed = True
                elif used is not None and mac not in used:
                    self._reopen(mac, d)
            if changed:
                self._save()
            self.publish()

    def publish(self):
        """Today's visitors for the admin page and the screen (admin only, never the guests)."""
        names, now, rows = self.router.names(), self.now(), []
        for mac, d in self.state["devices"].items():
            if not d.get("started"):
                continue
            online = d.get("until", 0) > now
            rows.append({"phone": d.get("phone"), "mac": mac, "name": names.get(mac), "ip": d.get("ip"),
                         "state": "online" if online else "done", "started": d["started"],
                         "left": int(d["until"] - now) if online else 0, "ended": d.get("ended"),
                         "why": d.get("why"), "kb": d.get("kb", 0) if online else d.get("used", 0)})
        for mac, p in self.pending.items():
            if p["expires"] > now:
                rows.append({"phone": p["phone"], "mac": mac, "name": names.get(mac), "state": "waiting",
                             "started": p["expires"] - self.cfg["code_minutes"] * 60, "left": int(p["expires"] - now), "kb": 0})
        rows.sort(key=lambda r: (r["state"] != "online", -r["started"]))
        out = {"updated": int(now), "ssid": self.cfg["ssid"], "sms_today": self.state["sms_total"],
               "sms_limit": self.cfg["sms_total_per_day"], "session_minutes": self.cfg["session_minutes"],
               "session_mb": self.cfg["session_mb"], "test_numbers": len(self.cfg.get("allow_only") or []),
               "online": sum(r["state"] == "online" for r in rows), "visitors": rows}
        try:
            os.makedirs(os.path.dirname(self.public), mode=0o700, exist_ok=True)
            tmp = self.public + ".tmp"
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump(out, f)
            os.replace(tmp, self.public)
        except OSError:
            pass


def handler(service, page, home=None):
    class H(BaseHTTPRequestHandler):
        timeout = 15
        server_version, sys_version = "freewifi", ""

        def log_message(self, *a):
            pass    # no visitor log

        def reply(self, status, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(status)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))),
                         ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"),
                         ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def elsewhere(self):
            """A phone testing for internet asks for some other site: show it the way here."""
            if home and self.headers.get("Host") != home:
                self.send_response(302)
                for k, v in (("Location", "http://%s/" % home), ("Content-Length", "0"), ("Cache-Control", "no-store")):
                    self.send_header(k, v)
                self.end_headers()
                return True

        def mac(self):
            return service.router.mac(self.client_address[0])

        def do_GET(self):
            if self.elsewhere():
                return
            if self.path.split("?")[0] != "/api/status":
                return self.reply(200, page, "text/html; charset=utf-8")
            mac = self.mac()
            self.reply(200, service.status(mac, self.client_address[0]) if mac else {"step": "unknown"})

        def do_POST(self):
            if self.elsewhere():
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                # a JSON body cannot be posted from another web site without permission
                if not 0 < size <= 500 or self.headers.get_content_type() != "application/json":
                    raise ValueError
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                return self.reply(400, {"error": "try_later"})
            mac = self.mac()
            try:
                if not mac:
                    raise Refused("try_later")
                if self.path == "/api/send":
                    service.send(mac, data.get("phone", ""))
                elif self.path == "/api/verify":
                    service.verify(mac, data.get("code", ""), self.client_address[0])
                else:
                    return self.reply(404, {"error": "try_later"})
                self.reply(200, service.status(mac))
            except Refused as e:
                self.reply(200, {"error": str(e)})
    return H


def main():
    with open(os.path.join(CONF, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    with open(os.path.join(BASE, "page.html"), encoding="utf-8") as f:
        page = f.read()
    mb = cfg["session_mb"]
    cfg["data_en"] = "%g GB" % (mb / 1024) if mb >= 1024 else "%d MB" % mb
    cfg["data_ar"] = "%g جيجابايت" % (mb / 1024) if mb >= 1024 else "%d ميجابايت" % mb
    for k in ("ssid", "session_minutes", "session_mb", "code_minutes", "data_en", "data_ar"):
        page = page.replace("{{%s}}" % k, str(cfg[k]))
    service = Service(cfg, Router(cfg["sim_slot"]))
    address = sys.argv[1]       # the guest network address only, never 0.0.0.0
    home = "%s:%d" % (address, cfg["port"])
    while True:
        try:
            server = ThreadingHTTPServer((address, cfg["port"]), handler(service, page.encode(), home))
            break
        except OSError:         # the guest network is not up yet
            time.sleep(3)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    while True:
        time.sleep(5)
        try:
            service.tick()
        except Exception as e:      # housekeeping must survive one bad round
            print("tick: %r" % e, file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
