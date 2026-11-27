"""Check every stored listing against the mock's own ground truth (quickshelf_mock.serp()).

    python eval/verify_crawl.py

This only works because the mock ships its generator; against a real platform you can't do this, which is why
qs/checks.py does not use it. It's here to prove the crawler + storage store exactly what the platform served.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import quickshelf_mock as mock  # noqa: E402
from qs import db as qdb  # noqa: E402

FIELDS = ["position", "product_id", "brand", "price", "mrp", "in_stock", "sponsored"]


def main():
    con = qdb.connect()
    stored = {}
    for r in con.execute("SELECT * FROM results"):
        stored.setdefault((r["store_id"], r["keyword"], r["day"]), {})[r["position"]] = r
    pages = {(r["store_id"], r["keyword"], r["day"], r["page"]): r for r in con.execute("SELECT * FROM pages")}
    checked = mismatched = missing_unexplained = 0
    for s, *_ in mock.STORES:
        for k in mock.KEYWORDS:
            for d in mock.DAYS:
                truth = mock.serp(s, k, d)
                got = stored.get((s, k, d), {})
                for row in truth:
                    page = (row["position"] - 1) // 8 + 1
                    pg = pages.get((s, k, d, page))
                    if row["position"] not in got:
                        if not pg or pg["status"] != "ok":
                            continue  # known gap, reported by checks as not measured
                        missing_unexplained += 1
                        continue
                    checked += 1
                    g = got[row["position"]]
                    if any((bool(g[f]) if f in ("in_stock", "sponsored") else g[f]) != row[f] for f in FIELDS):
                        mismatched += 1
                extra = set(got) - {r["position"] for r in truth}
                mismatched += len(extra)
                if pages.get((s, k, d, 1)) and pages[(s, k, d, 1)]["status"] == "ok" and pages[(s, k, d, 1)]["total"] != len(truth):
                    mismatched += 1
    print("listings checked against ground truth: %d" % checked)
    print("mismatched: %d   missing without a recorded failure: %d" % (mismatched, missing_unexplained))
    ok = checked > 0 and mismatched == 0 and missing_unexplained == 0
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
