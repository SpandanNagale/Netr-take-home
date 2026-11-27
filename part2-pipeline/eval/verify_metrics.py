"""Compare every share the page and ask-box can show (qs.metrics, computed from the crawled DB) with the
independent ground truth (eval/ground_truth.py, computed from the mock's generator).

    python eval/verify_metrics.py
"""
import itertools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ground_truth as GT  # noqa: E402
from qs import metrics as M  # noqa: E402


def main():
    D = M.Data()
    # Searches our checks marked "not measured" are excluded from the truth too, so this compares like-for-like.
    # (That those searches really are missing, rather than silently dropped, is what verify_crawl.py checks.)
    GT.SKIP.update(k for k, v in D.cov.items() if v == "not_measured")
    print("not-measured searches excluded from both sides: %d" % len(GT.SKIP))
    pct = lambda x: None if x is None else round(x * 100, 1)
    periods = {"yesterday": [GT.DAYS[-1]], "last7": GT.LAST7, "prev7": GT.PREV7, "all": GT.DAYS, "from-11-Nov": GT.DAYS[10:]}
    n = bad = 0
    for brand, kw, city, (pn, days) in itertools.product(
            D.brands, [None] + [[k] for k in D.volume], [None] + D.cities, periods.items()):
        ours = M.share(D, brand, kw, D.store_ids(city=city) if city else None, days)
        truth = GT.share(brand, kw, city, None, days)
        n += 1
        if (pct(ours["organic"]), pct(ours["sponsored"])) != truth:
            bad += 1
            if bad <= 10:
                print("MISMATCH", brand, kw, city, pn, (pct(ours["organic"]), pct(ours["sponsored"])), truth)
    # per-store check for Peakfuel
    for s, (pn, days) in itertools.product(GT.CITY, periods.items()):
        n += 1
        o = M.share(D, "Peakfuel", None, [s], days)
        if (pct(o["organic"]), pct(o["sponsored"])) != GT.share(store=s, days=days):
            bad += 1
    ours_stock = {(a["title"], a["store"].split()[0]): a["out_since"] for a in M.stock_alerts(D)}
    truth_stock = GT.out_of_stock_streaks()
    stock_ok = ours_stock == truth_stock
    print("share checks: %d, mismatches: %d" % (n, bad))
    print("stock alerts: ours=%s truth=%s -> %s" % (ours_stock, truth_stock, "match" if stock_ok else "DIFFER"))
    ok = bad == 0 and stock_ok
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
