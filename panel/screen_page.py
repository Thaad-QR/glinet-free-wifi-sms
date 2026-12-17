# ---------- Free WiFi (community guest Wi-Fi) ----------
#
# /usr/lib/freewifi/freewifid.py publishes /tmp/freewifi/status.json; this
# only draws it. The full visitor number is shown here (owner's choice).

FREEWIFI_STATE = "/tmp/freewifi/status.json"
FREEWIFI_TEAL = (70, 205, 175)
FREEWIFI_AMBER = (245, 196, 90)
_freewifi_cache = {"ts": -1e9, "val": None}


def freewifi_state():
    """Cached 1s. Missing or old (daemon stopped) means off."""
    now = time.time()
    if 0 <= now - _freewifi_cache["ts"] < 1:
        return _freewifi_cache["val"]
    try:
        with open(FREEWIFI_STATE) as f:
            st = json.load(f)
        if abs(now - st["updated"]) > 60:
            st = None
    except Exception:
        st = None
    _freewifi_cache.update(ts=now, val=st)
    return st


def _freewifi_data(kb):
    if kb >= 1048576:
        return f"{kb / 1048576:.1f} GB"
    return f"{kb / 1024:.1f} MB" if kb >= 1024 else f"{kb} KB"


def panel_freewifi(st, conn_type=None, cell_signal=None):
    img, d = new_canvas()
    draw_header(d, "FREE WIFI", FREEWIFI_TEAL, conn_type, cell_signal)
    if not st:
        centered_text(d, W / 2, 120, "Off", font("default_bold", 30), DIM)
        centered_text(d, W / 2, 162, "Free WiFi is not running", font("default_medium", 13), DIM)
        draw_page_dots(d, PANEL_NAMES.index("freewifi"))
        return img
    now = time.time()
    rows = st.get("visitors") or []
    stats = [("Online", str(st.get("online", 0))),
             ("Visitors", str(sum(r["state"] != "waiting" for r in rows))),
             ("Codes", f"{st.get('sms_today', 0)}/{st.get('sms_limit', 0)}")]
    bw = (W - 16 * 2 - 8 * 2) / 3
    for i, (label, value) in enumerate(stats):
        x0 = 16 + i * (bw + 8)
        d.rounded_rectangle([x0, 44, x0 + bw, 98], radius=8, fill=_mix(BG, FG, .08))
        centered_text(d, x0 + bw / 2, 49, value, font("default_bold", 22), FREEWIFI_TEAL if i == 0 else FG)
        centered_text(d, x0 + bw / 2, 77, label, font("default_medium", 12), DIM)
    if st.get("test_numbers"):
        centered_text(d, W / 2, 104, "Test numbers only", font("default_medium", 12), FREEWIFI_AMBER)
    y = 124
    if not rows:
        centered_text(d, W / 2, 180, "No visitors yet today", font("default_medium", 14), DIM)
    gone = max(0, now - st["updated"])
    shown = rows[:4] if len(rows) <= 4 else rows[:3]
    for r in shown:
        p = r.get("phone") or ""
        num = p[:4] + " " + p[4:] if p else "No number"
        if r["state"] == "online":
            tag, col = f"{int(max(0, r['left'] - gone)) // 60} min left", FREEWIFI_TEAL
        elif r["state"] == "waiting":
            tag, col = "Waiting for code", FREEWIFI_AMBER
        else:
            tag, col = "Finished", DIM
        d.text((16, y), num, font=font("default_bold", 15), fill=FG)
        f = font("default_medium", 13)
        d.text((W - 16 - d.textlength(tag, font=f), y + 1), tag, font=f, fill=col)
        sub = (r.get("name") or "Unnamed device")[:18]
        used = "" if r["state"] == "waiting" else _freewifi_data(r.get("kb", 0))
        f = font("default_medium", 12)
        d.text((16, y + 20), sub, font=f, fill=DIM)
        d.text((W - 16 - d.textlength(used, font=f), y + 20), used, font=f, fill=DIM)
        y += 42
    if len(rows) > len(shown):
        centered_text(d, W / 2, y + 4, f"+{len(rows) - len(shown)} more on the web page", font("default_medium", 12), DIM)
    draw_page_dots(d, PANEL_NAMES.index("freewifi"))
    return img


