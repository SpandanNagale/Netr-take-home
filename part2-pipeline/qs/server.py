"""Morning page + ask-box API.   python -m qs.server  ->  http://127.0.0.1:8000

GET  /                 the page
GET  /api/dashboard    everything the page shows, as JSON
POST /api/ask          {"question": "...", "history": [{"role","content"}...]} -> answer + tool trace + number check
"""
import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import ask as A
from . import db as qdb
from . import metrics as M

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
_cache = {"mtime": None, "D": None, "dash": None}


def data():
    """Reload when the DB changes (e.g. after tonight's crawl + checks)."""
    m = os.path.getmtime(qdb.DEFAULT_DB)
    if _cache["mtime"] != m:
        D = M.Data()
        _cache.update(mtime=m, D=D, dash=build_dashboard(D))
    return _cache["D"], _cache["dash"]


def p(x):
    return None if x is None else round(x * 100, 1)


def focus(D, worst):
    """Daily series for the headline's keyword x city: our organic and sponsored share vs the competitor whose ads grew most."""
    if not worst:
        return None
    k, ss = worst["keyword"], D.store_ids(city=worst["city"])
    ch = worst["explain"]["brand_changes"]
    comp = max((b for b in ch if b != M.BRAND), key=lambda b: ch[b]["sponsored_change"] + ch[b]["organic_change"])
    rows = []
    for d in D.days:
        us, them = M.share(D, M.BRAND, [k], ss, [d]), M.share(D, comp, [k], ss, [d])
        rows.append({"day": d, "our_organic": p(us["organic"]), "our_sponsored": p(us["sponsored"]),
                     "comp_organic": p(them["organic"]), "comp_sponsored": p(them["sponsored"])})
    return {"keyword": k, "city": worst["city"], "since": worst["since"], "competitor": comp, "series": rows}


def build_dashboard(D):
    before, after = M.periods(D)
    h = M.headline(D)
    last_wk_same_day = D.day_range(end=before[-1], last_n=1) if before else []
    y, ly = h["yesterday"], M.share(D, days=last_wk_same_day)
    series = {}
    for c in D.cities:
        series[c] = [{"day": r["day"], "organic": p(r["organic"]), "sponsored": p(r["sponsored"]), "coverage": p(r["coverage"])}
                     for r in M.daily(D, stores=D.store_ids(city=c))]
    mv = M.movers(D, M.BRAND, before, after)
    losses = []
    # Normal week-to-week noise: organic share moves a couple of points, and the 2 ad slots rotate between brands,
    # so sponsored share swings ~10 pts with nobody doing anything. Only flag moves bigger than that.
    sig = lambda r, sgn: sgn * r["organic_change"] >= 0.05 or sgn * r["sponsored_change"] >= 0.15
    for r in [r for r in mv if r["impact"] < 0 and sig(r, -1)][:5]:
        ss = D.store_ids(city=r["city"])
        ex = M.explain(D, r["keyword"], ss, before, after)
        losses.append({**{k: (p(v) if isinstance(v, float) and k != "impact" else v) for k, v in r.items()},
                       "causes": ex["causes"]})
    gains = [{k: (p(v) if isinstance(v, float) and k != "impact" else v) for k, v in r.items()}
             for r in mv[::-1] if r["impact"] > 0 and sig(r, 1)][:3]
    kw_rows = []
    for k, vol in sorted(D.volume.items(), key=lambda kv: -kv[1]):
        a, b, yy = M.share(D, keywords=[k], days=before), M.share(D, keywords=[k], days=after), M.share(D, keywords=[k], days=[D.latest])
        v = yy["by_keyword"].get(k, {})
        na = [c for c in D.cities if (k, c) in D.na]
        kw_rows.append({"keyword": k, "monthly_searches": vol, "organic": p(yy["organic"]), "sponsored": p(yy["sponsored"]),
                        "organic_wk": p(b["organic"]),
                        "organic_wk_change": None if a["organic"] is None or b["organic"] is None else p(b["organic"] - a["organic"]),
                        "best_pos": None if not v.get("avg_best_organic_pos") else round(v["avg_best_organic_pos"], 1),
                        "coverage": p(yy["coverage"]), "not_sold_in": na})
    con = qdb.connect(readonly=True)
    cov = [dict(r) for r in con.execute(
        """SELECT day, SUM(status='complete') complete, SUM(status='first_screen_only') first_screen_only,
                  SUM(status='empty') empty, SUM(status='not_measured') not_measured FROM search_coverage
           WHERE store_id NOT IN (SELECT store_id FROM excluded_stores) GROUP BY day ORDER BY day""")]
    worst = h["worst"]
    return {
        "brand": M.BRAND, "latest": D.latest, "first": D.days[0], "cities": D.cities,
        "n_stores": len(D.stores), "n_keywords": len(D.volume),
        "headline": {"title": h["title"], "bullets": h["bullets"][1:] if worst else h["bullets"],
                     "causes": worst["explain"]["causes"] if worst else [],
                     "focus": worst and {"keyword": worst["keyword"], "city": worst["city"], "since": worst["since"]}},
        "kpis": {"organic": p(y["organic"]), "organic_lw": p(ly["organic"]), "sponsored": p(y["sponsored"]),
                 "sponsored_lw": p(ly["sponsored"]), "last_week_day": last_wk_same_day[0] if last_wk_same_day else None,
                 "coverage": p(y["coverage"]), "stock_alerts": len(M.stock_alerts(D))},
        "series": series,
        "focus": focus(D, worst),
        "brands": D.brands,
        "losses": losses, "gains": gains, "keywords": kw_rows,
        "stock_alerts": M.stock_alerts(D),
        "quality": {"issues": D.issues, "coverage_by_day": cov, "excluded": D.excluded},
        "periods": {"before": [before[0], before[-1]] if before else None, "after": [after[0], after[-1]]},
        "llm": A.provider(),
    }


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(STATIC, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        if self.path == "/api/dashboard":
            return self._send(200, data()[1])
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/ask":
            return self._send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            q = (body.get("question") or "").strip()[:1000]
            if not q:
                return self._send(400, {"error": "empty question"})
            hist = [m for m in body.get("history", [])[-8:] if m.get("role") in ("user", "assistant")]
            self._send(200, A.ask(q, hist, data()[0]))
        except Exception as e:  # keep the page alive; show the error in the chat
            self._send(200, {"answer": "Something went wrong: %s" % e, "trace": [], "verified": [], "unverified": []})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    data()
    print("Morning page on http://127.0.0.1:%d   (ask-box model: %s)" % (a.port, A.provider() or "none - set QS_LLM=ollama or a key (see README)"))
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
