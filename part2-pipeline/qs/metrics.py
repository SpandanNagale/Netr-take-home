"""Metrics the page and the ask-box both read from. One implementation, so the page and the chat can't disagree.

Definitions (also shown on the page):
  first screen       positions 1-8 (page 1). Position 20 is worth ~nothing, so all visibility numbers use only these.
  organic share      of the organic (unpaid) slots on the first screen, the % held by the brand. Earned visibility.
  sponsored share    of the sponsored (ad) slots on the first screen, the % held by the brand. Rented visibility.
                     Kept separate on purpose: one blended number hides a brand that's only visible because it pays.
  weighting          within a keyword, every real store counts equally (we have no per-store traffic);
                     across keywords, each keyword is weighted by its monthly searches.
  not applicable     a search that is empty everywhere in a city (category not sold there) is left out, not counted as 0.
  not measured       searches without a trustworthy page 1 are left out and reported as coverage < 100%.
  stock              a product is out of stock at a store on a day if every listing of it we saw there that day
                     said out of stock. If it didn't appear in any result, its stock is unknown (not "in stock").
"""
import os
from collections import defaultdict
from datetime import date, timedelta

from . import db as qdb

BRAND = os.environ.get("QS_BRAND", "Peakfuel")
FIRST_SCREEN = 8
MEASURED = ("complete", "first_screen_only")


class Data:
    """Everything loaded once into memory. 12 stores x 12 keywords x 14 days is ~40k rows."""

    def __init__(self, con=None):
        con = con or qdb.connect(readonly=True)
        self.excluded = {r["store_id"]: r["reason"] for r in con.execute("SELECT * FROM excluded_stores")}
        self.stores = {r["store_id"]: dict(r) for r in con.execute("SELECT * FROM stores")
                       if r["store_id"] not in self.excluded}
        self.volume = {r["keyword"]: r["monthly_searches"] for r in con.execute("SELECT * FROM keywords")}
        self.cov = {(r["store_id"], r["keyword"], r["day"]): r["status"] for r in con.execute("SELECT * FROM search_coverage")
                    if r["store_id"] in self.stores}
        self.days = sorted({d for (_, _, d) in self.cov})
        self.cities = sorted({s["city"] for s in self.stores.values()})
        self.brands = sorted({r[0] for r in con.execute("SELECT DISTINCT brand FROM results")})
        self.rows = defaultdict(list)      # (store, kw, day) -> all clean listings
        for r in con.execute("SELECT * FROM clean_results ORDER BY position"):
            self.rows[(r["store_id"], r["keyword"], r["day"])].append(dict(r))
        # a keyword is "not applicable" in a city if it was empty in every measured search there
        self.na = set()
        for c in self.cities:
            for k in self.volume:
                st = [v for (s, kw, _), v in self.cov.items() if kw == k and self.stores[s]["city"] == c and v != "not_measured"]
                if st and all(v == "empty" for v in st):
                    self.na.add((k, c))
        self.issues = [dict(r) for r in con.execute("SELECT * FROM quality_issues")]

    # ---- scope helpers ---------------------------------------------------------------------------
    def store_ids(self, city=None, store=None):
        out = []
        for s, info in sorted(self.stores.items()):
            if store and store not in (s, info["name"]) and store.lower() not in info["name"].lower():
                continue
            if city and info["city"].lower() != city.lower():
                continue
            out.append(s)
        return out

    def day_range(self, start=None, end=None, last_n=None):
        days = self.days
        if last_n:
            end = end or days[-1]
            e = date.fromisoformat(end)
            start = (e - timedelta(days=last_n - 1)).isoformat()
        return [d for d in days if (not start or d >= start) and (not end or d <= end)]

    @property
    def latest(self):
        return self.days[-1]


def _slot_counts(rows, brand):
    fs = [r for r in rows if r["position"] <= FIRST_SCREEN]
    org = [r for r in fs if not r["sponsored"]]
    sp = [r for r in fs if r["sponsored"]]
    mine_org = [r for r in org if r["brand"] == brand]
    return {"org": len(org), "org_b": len(mine_org), "sp": len(sp), "sp_b": sum(r["brand"] == brand for r in sp),
            "org_b_oos": sum(not r["in_stock"] for r in mine_org),
            "best_org": min((r["position"] for r in mine_org), default=None)}


def share(D, brand=BRAND, keywords=None, stores=None, days=None):
    """Volume-weighted first-screen organic and sponsored share for `brand` over a scope.
    Returns shares as fractions (None when nothing in scope was measured) plus coverage."""
    keywords = keywords or list(D.volume)
    stores = stores or list(D.stores)
    days = D.days if days is None else days  # [] means "no days", not "all days"
    per_kw, applicable, measured, not_measured = {}, 0, 0, []
    for k in keywords:
        acc = defaultdict(float)
        n = 0
        for s in stores:
            if (k, D.stores[s]["city"]) in D.na:
                continue
            for d in days:
                st = D.cov.get((s, k, d))
                if st is None:
                    continue
                applicable += 1
                if st not in MEASURED:
                    if st == "not_measured":
                        not_measured.append((s, k, d))
                    continue
                measured += 1
                c = _slot_counts(D.rows[(s, k, d)], brand)
                n += 1
                acc["org"] += c["org_b"] / c["org"] if c["org"] else 0
                acc["sp"] += c["sp_b"] / c["sp"] if c["sp"] else 0
                acc["oos"] += c["org_b_oos"] / c["org"] if c["org"] else 0
                acc["on_fs"] += c["best_org"] is not None
                if c["best_org"] is not None:
                    acc["best_sum"] += c["best_org"]
                    acc["best_n"] += 1
        if n:
            per_kw[k] = {"organic": acc["org"] / n, "sponsored": acc["sp"] / n, "organic_oos": acc["oos"] / n,
                         "on_first_screen": acc["on_fs"] / n,
                         "avg_best_organic_pos": acc["best_sum"] / acc["best_n"] if acc["best_n"] else None,
                         "searches": n, "volume": D.volume[k]}
    wsum = sum(v["volume"] for v in per_kw.values())
    out = {"brand": brand, "searches_measured": measured, "searches_applicable": applicable,
           "coverage": measured / applicable if applicable else None, "not_measured": not_measured[:20]}
    for m in ("organic", "sponsored", "organic_oos", "on_first_screen"):
        out[m] = sum(v[m] * v["volume"] for v in per_kw.values()) / wsum if wsum else None
    out["by_keyword"] = per_kw
    return out


def daily(D, brand=BRAND, keywords=None, stores=None, days=None):
    return [dict(day=d, **{k: v for k, v in share(D, brand, keywords, stores, [d]).items() if k != "by_keyword"})
            for d in (days or D.days)]


def brand_shares(D, keywords=None, stores=None, days=None):
    """Every brand's organic/sponsored first-screen share over a scope (who holds the shelf)."""
    out = {}
    for b in D.brands:
        s = share(D, b, keywords, stores, days)
        out[b] = {"organic": s["organic"], "sponsored": s["sponsored"]}
    return out


def periods(D, end=None, length=7):
    end = end or D.latest
    cur = D.day_range(end=end, last_n=length)
    prev_end = (date.fromisoformat(cur[0]) - timedelta(days=1)).isoformat()
    prev = D.day_range(end=prev_end, last_n=length)
    return prev, cur


def movers(D, brand=BRAND, before=None, after=None, by="city"):
    """Keyword x city (or x store) changes in organic and sponsored share, ranked by search-volume impact."""
    if before is None or after is None:
        before, after = periods(D)
    groups = {c: D.store_ids(city=c) for c in D.cities} if by == "city" else {s: [s] for s in D.stores}
    out = []
    for g, ss in groups.items():
        for k in D.volume:
            a, b = share(D, brand, [k], ss, before), share(D, brand, [k], ss, after)
            if a["organic"] is None or b["organic"] is None:
                continue
            d_org, d_sp = b["organic"] - a["organic"], b["sponsored"] - a["sponsored"]
            out.append({"keyword": k, ("city" if by == "city" else "store"): g if by == "city" else "%s %s" % (g, D.stores[g]["name"]),
                        "monthly_searches": D.volume[k],
                        "organic_before": a["organic"], "organic_after": b["organic"], "organic_change": d_org,
                        "sponsored_before": a["sponsored"], "sponsored_after": b["sponsored"], "sponsored_change": d_sp,
                        "impact": (d_org + d_sp) * D.volume[k]})
    return sorted(out, key=lambda r: r["impact"])


def first_change_day(D, brand, keywords, stores, field="organic", min_drop=0.1):
    """The first day the daily share fell below the earlier baseline by min_drop and stayed down."""
    ser = [(r["day"], r[field]) for r in daily(D, brand, keywords, stores) if r[field] is not None]
    for i in range(3, len(ser)):
        base = sum(v for _, v in ser[:i]) / i
        if all(v <= base - min_drop for _, v in ser[i:]):
            return ser[i][0]
    return None


def stock_status(D, brand=BRAND, stores=None, days=None):
    """(product, store, day) -> 'in' | 'out' from every listing seen (all positions, not just first screen)."""
    stores = set(stores or D.stores)
    days = set(days or D.days)
    seen = defaultdict(lambda: [0, 0])
    titles = {}
    for (s, k, d), rows in D.rows.items():
        if s not in stores or d not in days:
            continue
        for r in rows:
            if r["brand"] != brand:
                continue
            key = (r["product_id"], s, d)
            seen[key][0] += 1
            seen[key][1] += not r["in_stock"]
            titles[r["product_id"]] = r["title"]
    return {k: ("out" if oos == n else "in") for k, (n, oos) in seen.items()}, titles


def stock_alerts(D, brand=BRAND, min_days=3):
    """Products out of stock at a store for >= min_days consecutive days up to the latest day,
    Short blips are normal (~8% of listings show out of stock on any day), so we need 3+ days in a row."""
    st, titles = stock_status(D, brand)
    alerts = []
    for p in sorted({p for p, _, _ in st}):
        for s in D.stores:
            streak, since = 0, None
            for d in reversed(D.days):
                v = st.get((p, s, d))
                if v == "out":
                    streak, since = streak + 1, d
                elif v == "in":
                    break
                # unknown (not seen that day): don't extend, don't break
            if streak >= min_days:
                elsewhere = [st.get((p, o, D.latest)) for o in D.stores if o != s]
                in_elsewhere = sum(v == "in" for v in elsewhere)
                alerts.append({"product_id": p, "title": titles[p], "store": "%s %s" % (s, D.stores[s]["name"]),
                               "city": D.stores[s]["city"], "out_since": since, "days_out": streak,
                               "in_stock_at_other_stores": "%d of %d" % (in_elsewhere, sum(v is not None for v in elsewhere))})
    return sorted(alerts, key=lambda a: (a["out_since"], a["store"]))


def explain(D, keyword, stores, before, after, brand=BRAND):
    """Why did our share change on this keyword in these stores? Competitor ads / competitor organic / our stock."""
    a = brand_shares(D, [keyword], stores, before)
    b = brand_shares(D, [keyword], stores, after)
    deltas = {br: {"organic_change": (b[br]["organic"] or 0) - (a[br]["organic"] or 0),
                   "sponsored_change": (b[br]["sponsored"] or 0) - (a[br]["sponsored"] or 0),
                   "organic_before": a[br]["organic"], "sponsored_before": a[br]["sponsored"],
                   "organic_after": b[br]["organic"], "sponsored_after": b[br]["sponsored"]} for br in D.brands}
    comps = {k: v for k, v in deltas.items() if k != brand}
    top_org = max(comps.items(), key=lambda kv: kv[1]["organic_change"])
    top_sp = max(comps.items(), key=lambda kv: kv[1]["sponsored_change"])
    causes = []
    if top_sp[1]["sponsored_change"] >= 0.2:
        causes.append("%s ads: they now hold %.0f%% of sponsored slots (%+.0f pts)" % (
            top_sp[0], (top_sp[1]["sponsored_after"] or 0) * 100, top_sp[1]["sponsored_change"] * 100))
    my_org = deltas[brand]["organic_change"]
    if my_org <= -0.05:
        per_store = []
        for s in stores:
            x, y = share(D, brand, [keyword], [s], before)["organic"], share(D, brand, [keyword], [s], after)["organic"]
            if x is not None and y is not None:
                per_store.append(y - x)
        down = sum(v <= -0.05 for v in per_store)
        gainers = sorted(((k, v["organic_change"]) for k, v in comps.items() if v["organic_change"] > 0.01),
                         key=lambda kv: -kv[1])[:3]
        causes.append("our organic share fell %.0f pts, in %d of %d stores; the slots went to %s" % (
            -my_org * 100, down, len(per_store),
            ", ".join("%s (%+.0f)" % (k, v * 100) for k, v in gainers) or "no single competitor"))
    stock = [x for x in stock_alerts(D, brand) if x["store"].split()[0] in stores]
    kw_products = {r["product_id"] for s in stores for d in D.days for r in D.rows[(s, keyword, d)] if r["brand"] == brand}
    stock = [x for x in stock if x["product_id"] in kw_products]
    if stock:
        causes.append("our stock: %s (still listed, but can't be bought there)" % "; ".join(
            "%s out at %s since %s" % (x["title"], x["store"], x["out_since"]) for x in stock))
    return {"keyword": keyword, "stores": stores, "before": [before[0], before[-1]], "after": [after[0], after[-1]],
            "brand_changes": deltas, "causes": causes or ["no single clear cause; change is within normal day-to-day movement"],
            "stock_alerts": stock}


def headline(D, brand=BRAND):
    """The one message for the morning, plus the 2-4 supporting facts behind it."""
    before, after = periods(D)
    y = share(D, brand, days=[D.latest])
    wk, pwk = share(D, brand, days=after), share(D, brand, days=before)
    direction = lambda a, b: "n/a" if a is None or b is None else "down" if a < b - 0.005 else "up" if a > b + 0.005 else "flat"
    if pwk["organic"] is None:  # fewer than 8 days of data: nothing to compare against yet
        bullets = ["Yesterday (%s): %.0f%% of organic first-screen slots, %.0f%% of sponsored slots, volume-weighted "
                   "across %d keywords and %d stores." % (D.latest, y["organic"] * 100, y["sponsored"] * 100,
                                                         len(D.volume), len(D.stores)),
                   "Only %d day(s) of data so far (%s to %s). Week-on-week comparisons start once there are 8 days." % (
                       len(D.days), D.days[0], D.latest)]
        return {"title": "%s holds %.0f%% of organic first-screen slots (%s). Not enough history yet for trends." % (
                    brand, y["organic"] * 100, D.latest),
                "bullets": bullets, "text": " ".join(bullets), "yesterday": y, "week": wk, "prev_week": pwk, "worst": None}
    bullets = ["Yesterday (%s): %.0f%% of organic first-screen slots, %.0f%% of sponsored slots, volume-weighted "
               "across %d keywords and %d stores." % (D.latest, y["organic"] * 100, y["sponsored"] * 100,
                                                     len(D.volume), len(D.stores)),
               "Last 7 days vs the 7 before: organic %s (%.0f%% vs %.0f%%), sponsored %s (%.0f%% vs %.0f%%)." % (
                   direction(wk["organic"], pwk["organic"]), wk["organic"] * 100, pwk["organic"] * 100,
                   direction(wk["sponsored"], pwk["sponsored"]), wk["sponsored"] * 100, pwk["sponsored"] * 100)]
    mv = movers(D, brand, before, after)
    worst = mv[0] if mv and mv[0]["impact"] < 0 else None
    detail, title = None, "%s visibility is %s week on week." % (brand, direction(wk["organic"], pwk["organic"]))
    if worst:
        k, city = worst["keyword"], worst["city"]
        ss = D.store_ids(city=city)
        since = first_change_day(D, brand, [k], ss) or first_change_day(D, brand, [k], ss, "sponsored")
        pre, post = ([d for d in D.days if d < since], [d for d in D.days if d >= since]) if since else (before, after)
        a, b = share(D, brand, [k], ss, pre), share(D, brand, [k], ss, post)
        ex = explain(D, k, ss, pre, post, brand)
        detail = {"keyword": k, "city": city, "since": since, "before": pre, "after": post,
                  "organic_before": a["organic"], "organic_after": b["organic"],
                  "sponsored_before": a["sponsored"], "sponsored_after": b["sponsored"], "explain": ex}
        title = "We're losing '%s' in %s%s: organic share %.0f%% → %.0f%%." % (
            k, city, " since %s" % "{0.day} {0:%b}".format(date.fromisoformat(since)) if since else " this week",
            a["organic"] * 100, b["organic"] * 100)
        bullets.insert(0, "'%s' is our biggest keyword (%s searches/month). Why: %s." % (
            k, format(D.volume[k], ","), "; ".join(ex["causes"])) if D.volume[k] == max(D.volume.values()) else
            "'%s' (%s searches/month). Why: %s." % (k, format(D.volume[k], ","), "; ".join(ex["causes"])))
    return {"title": title, "bullets": bullets, "text": title + " " + " ".join(bullets),
            "yesterday": y, "week": wk, "prev_week": pwk, "worst": detail}
