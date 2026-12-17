// Free WiFi page. Loaded by GL's panel with eval(); Vue is runtime-only: render(h) only.
module.exports = (function () {
  "use strict";
  var CSS = [
    ".fwa{max-width:1500px;color:var(--text-primary,#1f2937);font-size:14px;line-height:1.55}",
    ".fwa *{box-sizing:border-box}",
    ".fwa h2{font-size:24px;font-weight:600;margin:0 0 20px}",
    ".fwa h3{font-size:16px;font-weight:600;margin:0 0 14px}",
    ".fwa-card{background:var(--bg-card,#fff);border:1px solid var(--border,#e3e6ec);border-radius:8px;padding:20px 22px;min-width:0}",
    ".fwa-top{display:flex;flex-wrap:wrap;align-items:center;gap:14px 44px;border-left:6px solid #98a0b0;margin-bottom:20px}",
    ".fwa-top.ok{border-left-color:#1f9d5b}",
    ".fwa-big{font-size:20px;font-weight:600}.ok .fwa-big{color:#18804a}",
    ".fwa-mut{color:var(--text-hint,#667085);font-size:13px}",
    ".fwa-val{font-weight:600;font-size:15px}",
    ".fwa table{width:100%;border-collapse:collapse}",
    ".fwa th{text-align:left;font-weight:400;color:var(--text-hint,#667085);padding:8px;font-size:13px;white-space:nowrap}",
    ".fwa td{padding:11px 8px;border-top:1px solid var(--border,#e3e6ec);overflow-wrap:anywhere;vertical-align:top}",
    ".fwa-num{font-variant-numeric:tabular-nums}",
    ".fwa-tag{display:inline-block;border-radius:5px;padding:2px 10px;font-size:13px;font-weight:600;background:#e6e9f0;color:#475067;white-space:nowrap}",
    ".fwa-tag.online{background:#d9f3e4;color:#14703f}.fwa-tag.waiting{background:#fff2cc;color:#6b5300}",
    ".fwa-bar{height:6px;border-radius:3px;background:#e6e9f0;margin-top:5px;overflow:hidden;max-width:160px}.fwa-bar i{display:block;height:100%;background:#1f9d5b}",
    ".fwa-scroll{overflow:auto}",
    ".fwa-err{color:#b01522;margin:0 0 14px}"
  ].join("\n");

  function clock(ts) {
    var d = new Date(ts * 1000), h = d.getHours(), m = d.getMinutes();
    return (h % 12 || 12) + ":" + (m < 10 ? "0" : "") + m + (h < 12 ? " AM" : " PM");
  }
  function left(s) {
    var m = Math.floor(s / 60), r = s % 60;
    return m + ":" + (r < 10 ? "0" : "") + r;
  }
  function data(kb) {
    return kb >= 1048576 ? parseFloat((kb / 1048576).toFixed(2)) + " GB" : kb >= 1024 ? (kb / 1024).toFixed(1) + " MB" : kb + " KB";
  }
  function phone(p) {
    return p ? "+974 " + p.slice(0, 4) + " " + p.slice(4) : "Not recorded";
  }

  return {
    name: "freewifi",
    data: function () { return { now: 0, state: null, loaded: false, misses: 0, tick: 0 }; },
    computed: {
      view: function () {
        var s = this.state;
        if (!this.loaded) return { status: "wait", text: this.misses ? "Cannot reach the router" : "Loading" };
        if (this.misses > 2) return { status: "off", text: "Cannot reach the router" };
        if (!s) return { status: "off", text: "Free WiFi is off" };
        if (Math.abs(this.now - s.updated) > 60) return { status: "off", text: "The service stopped responding" };
        return { status: "ok", text: s.test_numbers ? "On, test numbers only" : "On, open to visitors" };
      }
    },
    mounted: function () {
      var self = this;
      if (!document.getElementById("fwa-css")) {
        var el = document.createElement("style");
        el.id = "fwa-css"; el.textContent = CSS;
        document.head.appendChild(el);
      }
      this.load();
      this.timer = setInterval(function () { self.load(); }, 5000);
      this.second = setInterval(function () { self.tick++; }, 1000);
    },
    beforeDestroy: function () { clearInterval(this.timer); clearInterval(this.second); },
    methods: {
      load: function () {
        var self = this;
        if (!window.$rpcRequest) { this.misses++; return; }
        this.fetched = Date.now();
        return window.$rpcRequest("call", ["sid", "freewifi", "get_status", {}]).then(function (r) {
          self.now = r.now; self.state = r.state || null; self.loaded = true; self.misses = 0; self.fetched = Date.now();
        }).catch(function () { self.misses++; });
      },
      since: function () { this.tick; return Math.floor((Date.now() - (this.fetched || Date.now())) / 1000); },
      renderTop: function (h) {
        var v = this.view, s = this.state || {}, on = v.status === "ok";
        var item = function (label, value) { return h("div", [h("div", { staticClass: "fwa-mut" }, label), h("div", { staticClass: "fwa-val fwa-num" }, value)]); };
        var visitors = (s.visitors || []).filter(function (r) { return r.state !== "waiting"; }).length;
        return h("div", { staticClass: "fwa-card fwa-top", class: { ok: on } }, [
          h("div", { attrs: { role: "status" } }, [h("div", { staticClass: "fwa-big" }, on ? "Running" : "Not running"), h("div", { staticClass: "fwa-mut" }, v.text)]),
          on ? item("Online now", String(s.online)) : null,
          on ? item("Visitors today", String(visitors)) : null,
          on ? item("Code messages today", s.sms_today + " of " + s.sms_limit) : null,
          on ? item("Each visitor", s.session_minutes + " min or " + data(s.session_mb * 1024)) : null,
          on ? item("Network name", s.ssid) : null
        ]);
      },
      renderTable: function (h) {
        var self = this, s = this.state || {}, gone = this.since(), limit = (s.session_mb || 0) * 1024;
        var rows = (s.visitors || []).map(function (r) {
          var tag = r.state === "online" ? "Online" : r.state === "waiting" ? "Waiting for code" : r.why === "data" ? "Finished, data used up" : r.why === "time" ? "Finished, time is up" : "Finished";
          var rest = Math.max(0, r.left - gone);
          var pct = limit ? Math.min(100, r.kb / limit * 100) : 0;
          return h("tr", { key: r.mac + r.state }, [
            h("td", { staticClass: "fwa-num" }, phone(r.phone)),
            h("td", [h("div", r.name || "Unnamed device"), h("div", { staticClass: "fwa-mut fwa-num" }, r.mac + (r.ip ? " · " + r.ip : ""))]),
            h("td", [h("span", { staticClass: "fwa-tag", class: r.state }, tag)]),
            h("td", { staticClass: "fwa-num" }, clock(r.started)),
            h("td", { staticClass: "fwa-num" }, r.state === "done" ? (r.ended ? "Ended " + clock(r.ended) : "Ended") : left(rest)),
            h("td", { staticClass: "fwa-num" }, r.state === "waiting" ? "-" : [data(r.kb), h("div", { staticClass: "fwa-bar" }, [h("i", { style: { width: pct + "%" } })])])
          ]);
        });
        return h("div", { staticClass: "fwa-card" }, [
          h("h3", "Today's visitors"),
          rows.length ? h("div", { staticClass: "fwa-scroll" }, [h("table", [
            h("thead", [h("tr", ["Phone", "Device", "Status", "Started", "Time left", "Data used"].map(function (t) { return h("th", t); }))]),
            h("tbody", rows)])]) : h("div", { staticClass: "fwa-mut" }, "No visitors yet today."),
          h("div", { staticClass: "fwa-mut", style: { marginTop: "14px" } }, "The list starts again every day. Code messages stay in the router's SMS storage.")
        ]);
      }
    },
    render: function (h) {
      return h("div", { staticClass: "fwa" }, [
        h("h2", "Free WiFi"),
        this.renderTop(h),
        this.view.status === "ok" ? this.renderTable(h) : null
      ]);
    }
  };
})();
