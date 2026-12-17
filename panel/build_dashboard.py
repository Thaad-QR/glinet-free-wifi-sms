"""dashboard.py (live on the Mudi) + the Free WiFi page. Every anchor must match exactly once."""
import hashlib, os
H = os.path.dirname(os.path.abspath(__file__))
src = open(H + "/ref/dashboard.py", "rb").read()
LIVE = "98caa602c26bfd4cf79d20366b800191"
assert hashlib.md5(src).hexdigest() == LIVE, "not the live version"
s = src.decode()
def sub(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a)
    s = s.replace(a, b)
sub('"prayer", "guard", "wifiqr", "power"]', '"prayer", "guard", "freewifi", "wifiqr", "power"]')
sub("\nSCREEN_SLEEP_SH = ", "\n" + open(H + "/screen_page.py", encoding="utf-8").read() + "SCREEN_SLEEP_SH = ")
sub("""        elif name == "guard":
            return panel_guard(guard_state(), conn_type, cell_signal)
""", """        elif name == "guard":
            return panel_guard(guard_state(), conn_type, cell_signal)
        elif name == "freewifi":
            return panel_freewifi(freewifi_state(), conn_type, cell_signal)
""")
out = s.encode()
open(H + "/dashboard.py", "wb").write(out)
open(H + "/versions.txt", "w", newline="\n").write("ORIG_MD5=%s\nNEW_MD5=%s\n" % (LIVE, hashlib.md5(out).hexdigest()))
print("built", hashlib.md5(out).hexdigest())
