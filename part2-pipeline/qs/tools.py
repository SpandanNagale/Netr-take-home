"""Tools the ask-box model can call. Each is a thin wrapper over qs.metrics, so the chat and the page
compute numbers the same way. Shares come back as percentages rounded to 1 decimal, so the model has
nothing to convert. Every result carries its coverage so the model can say what wasn't measured."""
import re
import sqlite3

from . import db as qdb
from . import metrics as M

DAY_RE = re.compile(r"^2\d{3}-\d{2}-\d{2}$")


class ToolError(Exception):
    pass


def pct(x):
    return None if x is None else round(x * 100, 1)


# ---- argument resolution: forgiving on input, explicit about what was understood --------------------
def _kws(D, keywords):
    if not keywords:
        return list(D.volume)
    if isinstance(keywords, str):
        keywords = [keywords]
    out = []
    for k in keywords:
        m = [x for x in D.volume if x.lower() == k.lower().strip()]
        if not m:
            if k.strip().lower() in (b.lower() for b in D.brands):
                raise ToolError("%r is a brand, not a keyword: pass it as brand, and omit keywords to cover all "
                                "keywords" % k)
            raise ToolError("unknown keyword %r. Tracked keywords: %s" % (k, ", ".join(D.volume)))
        out.append(m[0])
    return out


def _stores(D, city=None, store=None, notes=None):
    if not isinstance(city or "", str) or not isinstance(store or "", str) or "," in (city or "") + (store or ""):
        raise ToolError("city and store take one name each; omit city for all cities, or call once per city")
    if store:
        sl = store.lower().strip()
        # someone may ask about a store we excluded as a duplicate
        con = qdb.connect(readonly=True)
        for r in con.execute("SELECT s.store_id, s.name, e.reason FROM excluded_stores e JOIN stores s USING(store_id)"):
            if sl in (r["store_id"].lower(), r["name"].lower()):
                twin = r["reason"].split()[2]
                if notes is not None:
                    notes.append("%s %s is excluded: %s. Using %s instead." % (r["store_id"], r["name"], r["reason"], twin))
                store = twin
                break
    ss = D.store_ids(city=city, store=store)
    if (city or store) and not ss:
        raise ToolError("no store matches city=%r store=%r. Stores: %s" % (
            city, store, "; ".join("%s %s (%s)" % (s, v["name"], v["city"]) for s, v in sorted(D.stores.items()))))
    return ss


PERIODS = ("yesterday", "last_7_days", "previous_7_days", "all")


def _period(D, period):
    if period not in PERIODS:
        raise ToolError("period must be one of %s" % ", ".join(PERIODS))
    if period == "previous_7_days":
        return _default_periods(D)[0]
    prev7, last7 = M.periods(D)
    return {"yesterday": [D.latest], "last_7_days": last7, "previous_7_days": prev7, "all": D.days}[period]


def _days(D, start=None, end=None, period=None):
    if period:
        return _period(D, period)
    for d in (start, end):
        if d and not DAY_RE.match(d):
            raise ToolError("dates must be YYYY-MM-DD, got %r" % d)
    # partly outside counts too: silently clipping 31 Oct-6 Nov to 1-6 Nov would compare a 6-day "week" with a 7-day one
    if any(d and not D.days[0] <= d <= D.latest for d in (start, end)):
        raise ToolError("no data for that range. Data covers %s to %s only. Omit the dates to use the defaults (last 7 "
                        "days vs the 7 before; explain_change also finds when a change started)." % (D.days[0], D.latest))
    days = D.day_range(start, end)
    if not days:
        raise ToolError("no data for that range. Data covers %s to %s only. Omit the dates to use the defaults (last 7 "
                        "days vs the 7 before; explain_change also finds when a change started)." % (D.days[0], D.latest))
    return days


def _default_periods(D):
    """Last 7 days vs the 7 before, or a clear error when there isn't a full earlier week of data yet."""
    before, after = M.periods(D)
    if not before:
        raise ToolError("not enough history for a week-on-week comparison: data covers %s to %s only. Pass explicit "
                        "before/after dates within that range." % (D.days[0], D.latest))
    return before, after


def _two_periods(D, a):
    """Explicit before/after dates, or None if the model gave none (callers pick their own default)."""
    if not a.get("before_start"):
        return None
    before = _days(D, a.get("before_start"), a.get("before_end"))
    after = _days(D, a.get("after_start"), a.get("after_end"))
    if set(before) & set(after):
        raise ToolError("before and after periods overlap (%s..%s vs %s..%s). Omit all four dates to use the default."
                        % (before[0], before[-1], after[0], after[-1]))
    return before, after


def _scope(D, a, notes):
    return _kws(D, a.get("keywords")), _stores(D, a.get("city"), a.get("store"), notes),         _days(D, a.get("start_day"), a.get("end_day"), a.get("period"))


def _share_out(s):
    return {"organic_share_pct": pct(s["organic"]), "sponsored_share_pct": pct(s["sponsored"]),
            "share_of_organic_slots_out_of_stock_pct": pct(s["organic_oos"]),
            "searches_with_brand_on_first_screen_organically_pct": pct(s["on_first_screen"]),
            "coverage_pct": pct(s["coverage"]), "searches_measured": s["searches_measured"],
            "searches_applicable": s["searches_applicable"],
            "not_measured_examples": ["%s/%s/%s" % x for x in s["not_measured"][:5]]}


# ---- tools -------------------------------------------------------------------------------------------
def overview(D, a):
    h = M.headline(D)
    return {"data_range": [D.days[0], D.latest], "yesterday": D.latest, "brand": M.BRAND,
            "stores": {s: "%s (%s)" % (v["name"], v["city"]) for s, v in sorted(D.stores.items())},
            "excluded_stores": D.excluded, "keywords_monthly_searches": D.volume,
            "not_applicable": ["'%s' in %s (no results ever)" % x for x in sorted(D.na)],
            "morning_summary": h["title"], "summary_points": h["bullets"],
            "data_quality_issues": [i["message"] for i in D.issues]}


def visibility(D, a):
    notes = []
    kws, ss, days = _scope(D, a, notes)
    brand = a.get("brand") or M.BRAND
    if brand not in D.brands:
        raise ToolError("unknown brand %r. Brands: %s" % (brand, ", ".join(D.brands)))
    s = M.share(D, brand, kws, ss, days)
    out = {"brand": brand, "scope": {"keywords": kws if a.get("keywords") else "all (volume-weighted)",
                                    "stores": ss, "days": [days[0], days[-1]]}, **_share_out(s)}
    if len(kws) > 1:
        out["by_keyword"] = {k: {"organic_share_pct": pct(v["organic"]), "sponsored_share_pct": pct(v["sponsored"]),
                                 "avg_best_organic_position": None if v["avg_best_organic_pos"] is None else round(v["avg_best_organic_pos"], 1),
                                 "monthly_searches": v["volume"]} for k, v in s["by_keyword"].items()}
    elif s["by_keyword"]:
        v = next(iter(s["by_keyword"].values()))
        out["avg_best_organic_position"] = None if v["avg_best_organic_pos"] is None else round(v["avg_best_organic_pos"], 1)
    if not s["by_keyword"]:
        na = sorted({"'%s' in %s" % (k, D.stores[x]["city"]) for k in kws for x in ss if (k, D.stores[x]["city"]) in D.na})
        out["note"] = ("not applicable: %s returns no products on any day (category not sold there). Report it "
                       "as not applicable, never as zero visibility." % ", ".join(na)) if na else "nothing in this scope was measured"
        for f in ("organic_share_pct", "sponsored_share_pct", "coverage_pct"):
            out[f] = "not applicable (not sold here)" if na else "not measured"
    if a.get("daily"):
        out["daily"] = [{"day": r["day"], "organic_share_pct": pct(r["organic"]), "sponsored_share_pct": pct(r["sponsored"]),
                         "coverage_pct": pct(r["coverage"])} for r in M.daily(D, brand, kws, ss, days)]
    if notes:
        out["notes"] = notes
    return out


def compare_periods(D, a):
    notes = []
    kws = _kws(D, a.get("keywords"))
    ss = _stores(D, a.get("city"), a.get("store"), notes)
    before, after = _two_periods(D, a) or _default_periods(D)
    brand = a.get("brand") or M.BRAND
    x, y = M.share(D, brand, kws, ss, before), M.share(D, brand, kws, ss, after)
    out = {"brand": brand, "scope": {"keywords": kws if a.get("keywords") else "all (volume-weighted)", "stores": ss},
           "before": {"days": [before[0], before[-1]], **_share_out(x)},
           "after": {"days": [after[0], after[-1]], **_share_out(y)}}
    if x["organic"] is not None and y["organic"] is not None:
        out["organic_change_pts"] = round((y["organic"] - x["organic"]) * 100, 1)
        out["sponsored_change_pts"] = round((y["sponsored"] - x["sponsored"]) * 100, 1)
    if len(kws) == 1:  # "how did we do on X?" needs the why too; small models won't make a second call for it
        e = M.explain(D, kws[0], ss, before, after)
        out["why"] = e["causes"]
        top = sorted((b for b in e["brand_changes"] if b != M.BRAND),
                     key=lambda b: -abs(e["brand_changes"][b]["organic_change"]) - abs(e["brand_changes"][b]["sponsored_change"]))[:3]
        out["biggest_competitor_changes"] = _brand_changes({b: e["brand_changes"][b] for b in top})
    if notes:
        out["notes"] = notes
    return out


def brand_shares(D, a):
    notes = []
    kws, ss, days = _scope(D, a, notes)
    bs = M.brand_shares(D, kws, ss, days)
    return {"scope": {"keywords": kws if a.get("keywords") else "all", "stores": ss, "days": [days[0], days[-1]]},
            "brands": {b: {"organic_share_pct": pct(v["organic"]), "sponsored_share_pct": pct(v["sponsored"])}
                       for b, v in sorted(bs.items(), key=lambda kv: -(kv[1]["organic"] or 0))},
            **({"notes": notes} if notes else {})}


def _brand_changes(changes):
    """Before, after and change for each brand, so the model never has to subtract to get one of them."""
    return {b: {"organic_share_before_pct": pct(v["organic_before"]), "organic_share_after_pct": pct(v["organic_after"]),
                "organic_change_pts": round(v["organic_change"] * 100, 1),
                "sponsored_share_before_pct": pct(v["sponsored_before"]),
                "sponsored_share_after_pct": pct(v["sponsored_after"]),
                "sponsored_change_pts": round(v["sponsored_change"] * 100, 1)} for b, v in changes.items()}


def explain_change(D, a):
    notes = []
    kw = _kws(D, a["keyword"])[0]
    ss = _stores(D, a.get("city"), a.get("store"), notes)
    if _two_periods(D, a):
        before, after = _two_periods(D, a)
    else:
        since = M.first_change_day(D, M.BRAND, [kw], ss) or M.first_change_day(D, M.BRAND, [kw], ss, "sponsored")
        before, after = ([d for d in D.days if d < since], [d for d in D.days if d >= since]) if since else _default_periods(D)
        notes.append("change point detected on %s" % since if since else "no lasting change point; comparing last 7 days with the 7 before")
    e = M.explain(D, kw, ss, before, after)
    return {"keyword": kw, "stores": ss, "before_days": e["before"], "after_days": e["after"], "causes": e["causes"],
            "brand_changes": _brand_changes(e["brand_changes"]),
            "notes": notes}


def top_movers(D, a):
    by = a.get("by", "city")
    before, after = _two_periods(D, a) or _default_periods(D)
    rows = M.movers(D, M.BRAND, before, after, by=by)
    fmt = lambda r: {**{k: v for k, v in r.items() if not isinstance(v, float)},
                     **{k + ("_pts" if "change" in k else "_pct"): round(v * 100, 1) for k, v in r.items()
                        if isinstance(v, float) and k != "impact"}}
    return {"before": [before[0], before[-1]], "after": [after[0], after[-1]],
            "ranked_by": "change in (organic + sponsored share) x monthly searches",
            "biggest_losses": [fmt(r) for r in rows[:8]], "biggest_gains": [fmt(r) for r in rows[::-1][:5]]}


def stock(D, a):
    notes = []
    brand = a.get("brand") or M.BRAND
    ss = _stores(D, a.get("city"), a.get("store"), notes)
    days = _days(D, a.get("start_day"), a.get("end_day"), a.get("period"))
    st, titles = M.stock_status(D, brand, ss, days)
    out = {"brand": brand, "alerts_3plus_days_out": [x for x in M.stock_alerts(D, brand) if x["store"].split()[0] in ss],
           "method": "product is 'out' at a store on a day if every listing we saw said out of stock; 'unknown' if it "
                     "didn't appear in any search result there that day"}
    prod = a.get("product")
    if prod:
        pids = [p for p, t in titles.items() if prod.lower() in t.lower() or prod.upper() == p]
        if not pids:
            raise ToolError("no %s product matching %r was seen" % (brand, prod))
        out["daily_status"] = {"%s %s" % (p, titles[p]): {s: {d: st.get((p, s, d), "unknown") for d in days} for s in ss}
                               for p in pids[:3]}
    else:
        outs = sorted({(titles[p], s, d) for (p, s, d), v in st.items() if v == "out"}, key=lambda x: (x[2], x[1]))
        out["all_out_of_stock_observations"] = len(outs)
        out["out_of_stock_on_last_day"] = [{"product": t, "store": s} for t, s, d in outs if d == days[-1]]
        out["how_to_read"] = ("alerts_3plus_days_out are the real problems: name each product and store. Single-day outs "
                              "are mostly random blips (about 1 in 12 listings shows out of stock on any day).")
    if notes:
        out["notes"] = notes
    return out


def data_quality(D, a):
    con = qdb.connect(readonly=True)
    by_day = [dict(r) for r in con.execute(
        """SELECT day, SUM(status='complete') complete, SUM(status='first_screen_only') first_screen_only,
                  SUM(status='empty') empty, SUM(status='not_measured') not_measured FROM search_coverage
           WHERE store_id NOT IN (SELECT store_id FROM excluded_stores) GROUP BY day ORDER BY day""")]
    return {"issues": D.issues, "coverage_by_day": by_day, "excluded_stores": D.excluded,
            "not_applicable": ["'%s' in %s: category not sold there, no share figure" % x for x in sorted(D.na)],
            "what_is_never_measured": ["sales, orders, revenue or conversion (we only see search results)",
                                       "units in stock (only in stock yes/no)",
                                       "search volume by store or day (only monthly volume per keyword)",
                                       "anything outside %s to %s, or other cities/stores" % (D.days[0], D.latest),
                                       "keywords other than the %d tracked" % len(D.volume)]}


SQL_TABLES = """clean_results(store_id, keyword, day, position, product_id, title, brand, price, mrp, in_stock 0/1,
  sponsored 0/1, page, city, coverage)  -- all trustworthy listings, duplicate store removed
search_coverage(store_id, keyword, day, status, total, reason)
stores(store_id, name, city, lat, lng); keywords(keyword, monthly_searches); excluded_stores(store_id, reason)"""


def sql(D, a):
    q = a.get("query", "").strip().rstrip(";")
    if not re.match(r"(?is)^\s*(select|with)\b", q) or ";" in q:
        raise ToolError("only a single SELECT is allowed")
    con = sqlite3.connect("file:%s?mode=ro" % qdb.DEFAULT_DB, uri=True)
    con.set_progress_handler(lambda: 1 if _ticks() else 0, 10000)
    try:
        cur = con.execute(q)
        cols = [c[0] for c in cur.description]
        rows = cur.fetchmany(201)
    except sqlite3.Error as e:
        raise ToolError("SQL error: %s" % e)
    return {"columns": cols, "rows": rows[:200], "truncated": len(rows) > 200}


_tick = [0]


def _ticks():
    _tick[0] += 1
    return _tick[0] > 2000  # abort runaway queries


_scope_props = {
    "keywords": {"type": "array", "items": {"type": "string"}, "description": "tracked keywords; omit for all (volume-weighted)"},
    "city": {"type": "string", "description": "Bengaluru or Pune; omit for all"},
    "store": {"type": "string", "description": "store id (S01) or name (Koramangala); omit for all"},
    "period": {"type": "string", "enum": list(PERIODS),
               "description": "instead of computing dates: last_7_days = this week (ending yesterday), "
                              "previous_7_days = last week (the 7 days before that)"},
    "start_day": {"type": "string", "description": "YYYY-MM-DD inclusive"},
    "end_day": {"type": "string", "description": "YYYY-MM-DD inclusive"},
}
_period_props = {k: {"type": "string", "description": "YYYY-MM-DD; omit all four for last 7 days vs previous 7"}
                 for k in ("before_start", "before_end", "after_start", "after_end")}

TOOLS = {
    "overview": (overview, "Date range, stores, keywords with search volumes, today's headline summary and data-quality "
                           "issues. Call this first if you are unsure of names or dates.", {}),
    "visibility": (visibility, "First-screen organic and sponsored share for a brand (default Peakfuel) over any scope, "
                               "with coverage. Set daily=true for a day-by-day series.",
                   {**_scope_props, "brand": {"type": "string"}, "daily": {"type": "boolean"}}),
    "compare_periods": (compare_periods, "Brand share in two periods and the change in points.",
                        {**{k: v for k, v in _scope_props.items() if k not in ("start_day", "end_day", "period")}, "brand": {"type": "string"}, **_period_props}),
    "brand_shares": (brand_shares, "Every brand's organic and sponsored first-screen share over a scope (who holds the shelf).",
                     _scope_props),
    "explain_change": (explain_change, "Why Peakfuel's share on one keyword changed: competitor ads, competitor organic, "
                                       "our stock. Detects when the change started if no periods are given.",
                       {"keyword": {"type": "string"}, "city": _scope_props["city"], "store": _scope_props["store"], **_period_props}),
    "top_movers": (top_movers, "Keyword x city (or x store) where Peakfuel gained or lost most, weighted by search volume.",
                   {"by": {"type": "string", "enum": ["city", "store"]}, **_period_props}),
    "stock": (stock, "Out-of-stock alerts (3+ days) and stock observations for a brand's products; pass product for a "
                     "day-by-day grid.", {"brand": {"type": "string"}, "product": {"type": "string"},
                                          "city": _scope_props["city"], "store": _scope_props["store"],
                                          "period": _scope_props["period"], "start_day": _scope_props["start_day"],
                                          "end_day": _scope_props["end_day"]}),
    "data_quality": (data_quality, "What was and wasn't measured: coverage by day, excluded stores, known gaps, and "
                                   "things this data can never answer. Call this FIRST for any question about sales, "
                                   "revenue, orders, units or anything else that may not be measured.", {}),
    "sql": (sql, "Read-only SQL, only for questions the other tools can't answer (prices, titles, positions). Never "
                 "use it for shares: visibility returns them per keyword (by_keyword) the right way. Tables: " + SQL_TABLES,
            {"query": {"type": "string"}}),
}
REQUIRED = {"explain_change": ["keyword"], "sql": ["query"]}


def schemas():
    return [{"name": n, "description": d, "input_schema": {"type": "object", "properties": p, "required": REQUIRED.get(n, [])}}
            for n, (_, d, p) in TOOLS.items()]


def run(D, name, args):
    if name not in TOOLS:
        return {"error": "unknown tool %s" % name}
    unknown = set(args or {}) - set(TOOLS[name][2])
    if unknown:  # don't silently ignore e.g. "keyword" instead of "keywords": the answer would cover the wrong scope
        return {"error": "unknown argument(s) %s for %s. Valid: %s" % (sorted(unknown), name, ", ".join(TOOLS[name][2]))}
    _tick[0] = 0
    try:
        return TOOLS[name][0](D, args or {})
    except ToolError as e:
        return {"error": str(e)}
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return {"error": "bad arguments: %s" % e}
    except Exception as e:  # a tool bug must not kill the whole answer; the model sees the error and can say so
        return {"error": "tool failed (%s: %s). Tell the user this could not be computed." % (type(e).__name__, e)}
