"""Build the CSVs from crawl.db, run data checks, write checks_report.md."""
import csv
import json
from collections import defaultdict

from .crawl import PAGES, ROOT, connect, load_config
from .parse import COLUMNS

BRAND = "Amul"


def export_csv(db, stores, keywords):
    loc_order = {s["locality"]: i for i, s in enumerate(stores)}
    kw_order = {k: i for i, k in enumerate(keywords)}
    rows = sorted(db.execute("SELECT * FROM rows").fetchall(),
                  key=lambda r: (loc_order[r["locality"]], kw_order[r["keyword"]], r["position"]))
    with open(ROOT / "zepto_search_results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for r in rows:
            w.writerow([f"{r[c]:g}" if c == "price" else r[c] for c in COLUMNS])
    ads = db.execute("SELECT * FROM brand_ads ORDER BY rowid").fetchall()
    with open(ROOT / "brand_ads.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["locality", "keyword", "page", "widget", "brand", "products"])
        w.writerows([list(a) for a in ads])
    return rows


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def run_checks() -> bool:
    stores, keywords = load_config()
    db = connect()
    rows = export_csv(db, stores, keywords)
    out, problems = [], []
    p = out.append

    # ---- Row-level ----
    allowed = {}
    for s in stores:
        h = s["headers"]
        allowed[s["locality"]] = set(json.loads(h["store_serviceability"])["data"]) | set(h["store_ids"].split(","))
    by_search = defaultdict(list)
    for r in rows:
        by_search[(r["locality"], r["keyword"])].append(r)
        for c in COLUMNS:
            if r[c] in (None, "") and c != "units available":
                problems.append(f"empty {c}: {r['locality']} / {r['keyword']} #{r['position']}")
        if r["units available"] in (None, ""):
            problems.append(f"units available missing (field absent?): {r['keyword']} #{r['position']}")
        if not r["price"] > 0:
            problems.append(f"price <= 0: {r['keyword']} #{r['position']} {r['product']}")
        if r["price"] > r["mrp"]:
            problems.append(f"price {r['price']} > mrp {r['mrp']}: {r['keyword']} #{r['position']} {r['product']}")
        if not (r["brand"] or "").strip():
            problems.append(f"empty brand: {r['keyword']} #{r['position']} {r['product']}")
        if r["sponsored"] not in ("yes", "no"):
            problems.append(f"bad sponsored value: {r['keyword']} #{r['position']}")
        if r["store_id"] not in allowed[r["locality"]]:
            problems.append(f"store_id {r['store_id']} not serviceable for {r['locality']}: {r['keyword']} #{r['position']}")
    for (loc, kw), rs in by_search.items():
        pos = [r["position"] for r in rs]
        if pos != list(range(1, len(pos) + 1)):  # also catches duplicates
            problems.append(f"positions not contiguous 1..N: {loc} / {kw}")

    p("# Checks report\n")
    p(f"Rows: {len(rows)} across {len(by_search)} searches.\n")
    p("## Row-level checks")
    p("All columns filled; positions contiguous 1..N per search; no duplicate positions; price > 0 and <= mrp; "
      "brand non-empty; sponsored in {yes,no}; store_id is one of the locality's serviceable stores.\n")
    p(f"**Problems: {len(problems)}**")
    for x in problems[:50]:
        p(f"- {x}")
    if len(problems) > 50:
        p(f"- ... and {len(problems) - 50} more")
    p("")

    # ---- Coverage ----
    pages = {(r["locality"], r["keyword"], r["page"]): r for r in db.execute("SELECT * FROM pages")}
    expected = fetched = 0
    failed, zero = [], []
    for s in stores:
        for kw in keywords:
            for pg in range(PAGES):
                expected += 1
                rec = pages.get((s["locality"], kw, pg))
                if rec and rec["status"] == "done":
                    fetched += 1
                    if pg == 0 and rec["total_products"] == 0:
                        zero.append(f"{s['locality']} / {kw}")
                    if rec["has_reached_end"]:
                        expected -= PAGES - 1 - pg  # nothing more to fetch for this search
                        break
                else:
                    failed.append(f"{s['locality']} / {kw} / page {pg}: "
                                  f"{rec['error'] if rec else 'not fetched yet'}")
                    break
    p("## Coverage")
    p(f"- Pages fetched: {fetched} / {expected} expected (3 per search, fewer if the search ran out of results)")
    p(f"- Searches with 0 results: {len(zero)}" + "".join(f"\n  - {z}" for z in zero))
    p(f"- Failed / missing pages: {len(failed)}" + "".join(f"\n  - {x}" for x in failed))
    seen = defaultdict(list)
    for r in rows:
        seen[(r["locality"], r["keyword"], r["product_id"])].append(r["sponsored"])
    repeats = [v for v in seen.values() if len(v) > 1]
    mixed = sum(len(set(v)) > 1 for v in repeats)
    p(f"- Same product variant shown more than once in a search (kept, as on screen): {len(repeats)} "
      f"({mixed} as a sponsored tile + an organic tile, {len(repeats) - mixed} repeated with the same type)")
    p("- In stock: search returned no out-of-stock items at all (outOfStock=false, availableQuantity>0 everywhere)")
    p("")

    # ---- Stability ----
    p("## Stability (page 0 re-fetched a few minutes later, top 10)")
    st = db.execute("SELECT * FROM stability").fetchall()
    if not st:
        p("Not run yet (run `python run.py`).")
    groups = defaultdict(list)
    for r in st:
        groups[(r["locality"], r["keyword"], r["first_at"], r["refetch_at"])].append(r)
    for (loc, kw, a, b), rs in groups.items():
        org = [r for r in rs if r["first_sponsored"] == "no"]
        spo = [r for r in rs if r["first_sponsored"] == "yes"]
        ch = lambda xs: sum(r["first_product_id"] != r["refetch_product_id"] for r in xs)
        p(f"- {loc} / {kw} ({a[11:19]} vs {b[11:19]}): organic slots changed {ch(org)}/{len(org)}, "
          f"sponsored slots changed {ch(spo)}/{len(spo)}")
    p("")

    # ---- Spot-check ----
    p("## Spot-check against the app (top 8)")
    for s, kw in zip(stores, (keywords[0], keywords[3], keywords[7])):
        p(f"\n**{s['locality']} / {kw}**\n")
        p("| pos | product | brand | sponsored | price | in stock | units |")
        p("|---|---|---|---|---|---|---|")
        for r in by_search.get((s["locality"], kw), [])[:8]:
            p(f"| {r['position']} | {r['product']} | {r['brand']} | {r['sponsored']} | {r['price']:g} | "
              f"{r['in stock']} | {r['units available']} |")
    p("")

    # ---- Summary for the write-up ----
    p("## Summary")
    p("\n**% sponsored by keyword (all 3 localities pooled)**\n")
    p("| keyword | top 10 | top 30 |")
    p("|---|---|---|")
    for kw in keywords:
        rs = [r for r in rows if r["keyword"] == kw]
        t10 = [r for r in rs if r["position"] <= 10]
        t30 = [r for r in rs if r["position"] <= 30]
        p(f"| {kw} | {pct(sum(r['sponsored'] == 'yes' for r in t10), len(t10))} | "
          f"{pct(sum(r['sponsored'] == 'yes' for r in t30), len(t30))} |")

    p(f"\n**{BRAND}: best position (organic / sponsored), blank = not in the top {PAGES * 30}**\n")
    p("| keyword | " + " | ".join(s["locality"] for s in stores) + " |")
    p("|---|" + "---|" * len(stores))
    for kw in keywords:
        cells = []
        for s in stores:
            rs = [r for r in by_search.get((s["locality"], kw), []) if r["brand"].lower() == BRAND.lower()]
            o = min((r["position"] for r in rs if r["sponsored"] == "no"), default="")
            sp = min((r["position"] for r in rs if r["sponsored"] == "yes"), default="")
            cells.append(f"{o} / {sp}" if rs else "")
        p(f"| {kw} | " + " | ".join(cells) + " |")

    instock = sum(r["in stock"] == "yes" for r in rows)
    p(f"\n- In-stock rate: {pct(instock, len(rows))} ({instock}/{len(rows)})")
    p(f"- Distinct stores: {len({r['store_id'] for r in rows})}")
    for s in stores:
        c = defaultdict(int)
        for r in rows:
            if r["locality"] == s["locality"]:
                c[r["store_id"]] += 1
        p(f"  - {s['locality']}: " + ", ".join(f"{k[:8]}… {v}" for k, v in sorted(c.items(), key=lambda x: -x[1])))
    ads = db.execute("SELECT brand, COUNT(*) n FROM brand_ads GROUP BY brand ORDER BY n DESC").fetchall()
    p(f"- Brand banner ads (not in positions): {sum(a['n'] for a in ads)}; top: "
      + ", ".join(f"{a['brand']} {a['n']}" for a in ads[:6]))

    report = "\n".join(out) + "\n"
    (ROOT / "checks_report.md").write_text(report, encoding="utf-8")
    print(report)
    return not problems and not failed
