"""Independent ground truth, computed straight from the mock's generator (quickshelf_mock.serp), with no network,
no crawler, no DB and none of qs/. Written separately from qs/metrics.py on purpose: if both agree, the crawl,
storage, checks and metrics are all right.

Same definitions as the page: first screen = positions 1-8; organic and sponsored shares kept apart; within a
keyword every real store counts equally; across keywords weighted by monthly searches; empty searches excluded.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import quickshelf_mock as mock  # noqa: E402

REAL = [s for s in mock.STORES if s[0] not in mock.ALIAS]       # S07 is an alias of S03 in the generator
CITY = {s[0]: s[2] for s in REAL}
NAME = {s[0]: s[1] for s in REAL}
DAYS = mock.DAYS
_cache = {}
SKIP = set()   # (store, keyword, day) our pipeline reported as not measured; compare like-for-like


def serp(s, k, d):
    if (s, k, d) not in _cache:
        _cache[(s, k, d)] = mock.serp(s, k, d)
    return _cache[(s, k, d)]


def stores(city=None, store=None):
    return [s for s in CITY if (not city or CITY[s] == city) and (not store or s == store)]


def share(brand="Peakfuel", keywords=None, city=None, store=None, days=None):
    keywords = keywords or list(mock.KEYWORDS)
    days = days or DAYS
    tot_w = org = sp = 0.0
    for k in keywords:
        o = p = n = 0
        for s in stores(city, store):
            for d in days:
                if (s, k, d) in SKIP:
                    continue
                fs = [r for r in serp(s, k, d) if r["position"] <= 8]
                if not fs:
                    continue
                orgs = [r for r in fs if not r["sponsored"]]
                sps = [r for r in fs if r["sponsored"]]
                o += sum(r["brand"] == brand for r in orgs) / len(orgs)
                p += sum(r["brand"] == brand for r in sps) / len(sps)
                n += 1
        if n:
            w = mock.KEYWORDS[k]
            tot_w += w
            org += w * o / n
            sp += w * p / n
    if not tot_w:
        return None, None
    return round(100 * org / tot_w, 1), round(100 * sp / tot_w, 1)


def out_of_stock_streaks(brand="Peakfuel", min_days=3):
    """(product title, store) -> first day of an out-of-stock run reaching the last day."""
    seen = {}
    for s in CITY:
        for k in mock.KEYWORDS:
            for d in DAYS:
                for r in serp(s, k, d):
                    if r["brand"] == brand:
                        a = seen.setdefault((r["title"], s, d), [0, 0])
                        a[0] += 1
                        a[1] += not r["in_stock"]
    out = {}
    for (t, s) in {(t, s) for t, s, _ in seen}:
        run, since = 0, None
        for d in reversed(DAYS):
            v = seen.get((t, s, d))
            if v is None:
                continue
            if v[0] == v[1]:
                run, since = run + 1, d
            else:
                break
        if run >= min_days:
            out[(t, s)] = since
    return out


LAST7 = DAYS[-7:]
PREV7 = DAYS[-14:-7]

if __name__ == "__main__":
    print("Peakfuel overall, yesterday:", share(days=[DAYS[-1]]))
    print("protein bar, Bengaluru, from 11 Nov:", share(keywords=["protein bar"], city="Bengaluru", days=DAYS[10:]))
    print("Brawn protein bar Bengaluru from 11 Nov:", share("Brawn", ["protein bar"], "Bengaluru", days=DAYS[10:]))
    print("stock streaks:", out_of_stock_streaks())
