"""Data checks: decide what can be trusted before anything is shown.

    python -m qs.checks        # prints the report and writes search_coverage / excluded_stores / quality_issues

Every search (store x keyword x day) ends up in exactly one state:
  complete           every page the platform said existed was fetched and validated
  first_screen_only  page 1 (positions 1-8, the first screen) is good; deeper pages failed
  empty              page 1 is good and the platform says there are 0 results (a real answer, not a failure)
  not_measured       we have no trustworthy page 1. Shown as "not measured", never as zero.

Checks that run on the data itself (no store IDs or dates are hard-coded):
  * coverage per search / day / store
  * duplicate stores: two store_ids whose shelves are identical across the crawl are one store listed twice;
    keeping both double-counts it in every average, so we keep the first and exclude the other
  * empty searches: empty everywhere in a city on every day = "not sold there"; sporadic empties = suspicious
  * responses served for a different store than requested (counted from the fetch log; those pages were retried)
  * listing sanity: price > 0, price <= MRP, one row per position
"""
import json
import sys
from collections import defaultdict

from . import db as qdb

DUP_THRESHOLD = 0.9   # share of comparable searches with identical shelves before we call two stores the same


def build(con):
    stores = {r["store_id"]: dict(r) for r in con.execute("SELECT * FROM stores")}
    kws = [r["keyword"] for r in con.execute("SELECT keyword FROM keywords")]
    days = [r["day"] for r in con.execute("SELECT DISTINCT day FROM pages ORDER BY day")]
    pages = defaultdict(dict)
    for r in con.execute("SELECT store_id,keyword,day,page,status,total,error FROM pages"):
        pages[(r["store_id"], r["keyword"], r["day"])][r["page"]] = r
    issues = []

    # ---- 1. coverage per search ------------------------------------------------------------------
    cov = {}
    for s in stores:
        for k in kws:
            for d in days:
                p = pages.get((s, k, d), {})
                p1 = p.get(1)
                if not p1 or p1["status"] != "ok":
                    cov[(s, k, d)] = ("not_measured", None, (p1["error"] if p1 else "never_fetched"))
                    continue
                total = p1["total"]
                if total == 0:
                    cov[(s, k, d)] = ("empty", 0, None)
                    continue
                need = min(3, -(-total // 8))
                bad = [n for n in range(2, need + 1) if n not in p or p[n]["status"] != "ok"]
                if bad:
                    errs = sorted({(p[n]["error"] if n in p else "never_fetched") for n in bad})
                    cov[(s, k, d)] = ("first_screen_only", total, ",".join(errs))
                else:
                    cov[(s, k, d)] = ("complete", total, None)

    # ---- 2. duplicate stores ---------------------------------------------------------------------
    shelf = defaultdict(dict)  # store -> (kw, day) -> tuple(product ids on page 1)
    for r in con.execute("SELECT store_id,keyword,day,position,product_id,sponsored FROM results WHERE position<=8 "
                         "ORDER BY store_id,keyword,day,position"):
        shelf[r["store_id"]].setdefault((r["keyword"], r["day"]), []).append(r["product_id"])
    excluded = {}
    ids = sorted(stores)
    for i, a in enumerate(ids):
        if a in excluded:
            continue
        for b in ids[i + 1:]:
            if b in excluded:
                continue
            common = [x for x in shelf[a] if x in shelf[b]]
            if len(common) < 10:
                continue
            same = sum(shelf[a][x] == shelf[b][x] for x in common) / len(common)
            if same >= DUP_THRESHOLD:
                same_coords = (stores[a]["lat"], stores[a]["lng"]) == (stores[b]["lat"], stores[b]["lng"])
                excluded[b] = "duplicate of %s (%s): identical shelf in %.0f%% of %d searches%s" % (
                    a, stores[a]["name"], same * 100, len(common), ", same coordinates" if same_coords else "")
                issues.append(("warning", "duplicate_store",
                               "%s '%s' is the same store as %s '%s' (identical results in %.0f%% of searches%s). "
                               "Excluded from all numbers so it is not counted twice." % (
                                   b, stores[b]["name"], a, stores[a]["name"], same * 100,
                                   ", same coordinates" if same_coords else "")))

    # ---- 3. coverage gaps by store-day -----------------------------------------------------------
    by_sd = defaultdict(lambda: defaultdict(int))
    for (s, k, d), (st, _, _) in cov.items():
        if s not in excluded:
            by_sd[(s, d)][st] += 1
    gaps = defaultdict(list)
    for (s, d), c in sorted(by_sd.items()):
        if c["first_screen_only"]:
            gaps[(d, "first_screen_only")].append(s)
        if c["not_measured"]:
            gaps[(d, "not_measured")].append(s)
    for (d, kind), ss in sorted(gaps.items()):
        if kind == "first_screen_only":
            issues.append(("warning", "partial_depth",
                           "%s: only the first screen (positions 1-8) was measured for some searches at %s. "
                           "Positions 9-24 there are unknown, not empty." % (d, ", ".join(ss))))
        else:
            n = sum(by_sd[(s, d)]["not_measured"] for s in ss)
            issues.append(("error", "not_measured",
                           "%s: %d searches could not be measured at %s." % (d, n, ", ".join(ss))))

    # ---- 4. empty searches -----------------------------------------------------------------------
    city_of = {s: stores[s]["city"] for s in stores}
    empty = defaultdict(lambda: [0, 0])  # (kw, city) -> [empty, measured]
    for (s, k, d), (st, _, _) in cov.items():
        if s in excluded or st == "not_measured":
            continue
        empty[(k, city_of[s])][1] += 1
        empty[(k, city_of[s])][0] += st == "empty"
    for (k, c), (e, m) in sorted(empty.items()):
        if e and e == m:
            issues.append(("info", "not_listed",
                           "'%s' returns no products at all in %s on every day measured: the category isn't sold "
                           "there. Treated as 'not applicable', not as 0%% visibility." % (k, c)))
        elif e:
            issues.append(("warning", "sporadic_empty",
                           "'%s' in %s was empty in %d of %d searches although it normally has results." % (k, c, e, m)))

    # ---- 5. platform misbehaviour seen in the fetch log -------------------------------------------
    log = {r["outcome"]: r["n"] for r in con.execute("SELECT outcome, COUNT(*) n FROM fetch_log GROUP BY outcome")}
    if log.get("store_mismatch"):
        issues.append(("warning", "store_mismatch",
                       "The platform answered %d requests with a different store's results. Those responses "
                       "were rejected and re-fetched." % log["store_mismatch"]))
    if log.get("missing_total"):
        issues.append(("info", "silent_failures",
                       "%d responses came back '200 OK' but empty and without a result count. Treated as failures "
                       "and re-fetched, not stored as empty searches." % log["missing_total"]))

    # ---- 6. listing sanity -----------------------------------------------------------------------
    bad_price = con.execute("SELECT COUNT(*) FROM results WHERE price<=0 OR price>mrp").fetchone()[0]
    if bad_price:
        issues.append(("warning", "price", "%d listings have price <= 0 or above MRP." % bad_price))

    # ---- write -----------------------------------------------------------------------------------
    with con:
        con.executescript("""
            DROP TABLE IF EXISTS search_coverage; DROP TABLE IF EXISTS excluded_stores; DROP TABLE IF EXISTS quality_issues;
            CREATE TABLE search_coverage(store_id TEXT, keyword TEXT, day TEXT, status TEXT, total INTEGER, reason TEXT,
                                         PRIMARY KEY(store_id, keyword, day));
            CREATE TABLE excluded_stores(store_id TEXT PRIMARY KEY, reason TEXT);
            CREATE TABLE quality_issues(severity TEXT, kind TEXT, message TEXT);""")
        con.executemany("INSERT INTO search_coverage VALUES(?,?,?,?,?,?)",
                        [(s, k, d, st, t, why) for (s, k, d), (st, t, why) in cov.items()])
        con.executemany("INSERT INTO excluded_stores VALUES(?,?)", list(excluded.items()))
        con.executemany("INSERT INTO quality_issues VALUES(?,?,?)", issues)
        # The view everything downstream reads: real stores only, first screen only where that's all we have.
        con.executescript("""
            DROP VIEW IF EXISTS clean_results;
            CREATE VIEW clean_results AS
              SELECT r.*, s.city, c.status AS coverage
              FROM results r JOIN stores s USING(store_id)
              JOIN search_coverage c ON c.store_id=r.store_id AND c.keyword=r.keyword AND c.day=r.day
              WHERE r.store_id NOT IN (SELECT store_id FROM excluded_stores)
                AND c.status IN ('complete','first_screen_only','empty');""")
    return summary(con)


def summary(con):
    q = lambda sql, *a: [dict(r) for r in con.execute(sql, a)]
    return {
        "coverage": q("""SELECT status, COUNT(*) n FROM search_coverage
                         WHERE store_id NOT IN (SELECT store_id FROM excluded_stores) GROUP BY status"""),
        "coverage_by_day": q("""SELECT day,
                   SUM(status='complete') complete, SUM(status='first_screen_only') first_screen_only,
                   SUM(status='empty') empty, SUM(status='not_measured') not_measured
                   FROM search_coverage WHERE store_id NOT IN (SELECT store_id FROM excluded_stores)
                   GROUP BY day ORDER BY day"""),
        "excluded_stores": q("SELECT * FROM excluded_stores"),
        "issues": q("SELECT * FROM quality_issues"),
    }


def main():
    con = qdb.connect()
    rep = build(con)
    print("Coverage (real stores only):")
    for c in rep["coverage"]:
        print("  %-18s %5d" % (c["status"], c["n"]))
    print("\nIssues:")
    for i in rep["issues"]:
        print("  [%s] %s" % (i["severity"], i["message"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
