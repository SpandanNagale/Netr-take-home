"""QuickShelf crawler.

    python -m qs.crawler                      # crawl everything, resume if a DB already exists
    python -m qs.crawler --days 2026-11-14    # just one day

Design
- Unit of work is one search (store x keyword x day). Page 1 tells us `total`, which tells us how many more pages exist.
- Every page is committed in its own transaction together with its result rows, so killing the process
  (Ctrl+C or kill -9) at any moment loses at most the in-flight requests. On restart we skip pages with
  status='ok' and try everything else again, including pages that failed last time.
- We never trust a 200 by itself. A page is only accepted if it echoes what we asked for (store, keyword,
  day, page), carries an integer `total`, and has exactly the number of rows `total` implies at the right
  positions. A 200 with no `total` and no rows is the platform failing quietly, not an empty search.
- Client-side token bucket below the server's limit, plus honouring Retry-After on 429.
- Standard library only, same as the mock.
"""
import argparse
import json
import random
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from . import db as qdb

PAGE_SIZE = 8
MAX_PAGES = 3
DAYS = ["2026-11-%02d" % d for d in range(1, 15)]

MAX_ATTEMPTS = 5          # real failures (5xx, timeouts, bad bodies). 429s don't count, they have their own cap.
MAX_429 = 30
TIMEOUT_S = 4.0           # a healthy response takes milliseconds; a hung one is cheaper to retry than to wait for


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RateLimiter:
    def __init__(self, rate):
        self.rate, self.tokens, self.t, self.lock = rate, 1.0, time.monotonic(), threading.Lock()
        self.pause_until = 0.0

    def wait(self):
        while True:
            with self.lock:
                n = time.monotonic()
                if n < self.pause_until:
                    sleep = self.pause_until - n
                else:
                    self.tokens = min(self.rate, self.tokens + (n - self.t) * self.rate)
                    self.t = n
                    if self.tokens >= 1:
                        self.tokens -= 1
                        return
                    sleep = (1 - self.tokens) / self.rate
            time.sleep(sleep)

    def backoff(self, seconds):
        # A 429 means everyone is going too fast, not just this thread.
        with self.lock:
            self.pause_until = max(self.pause_until, time.monotonic() + seconds)


class PageError(Exception):
    def __init__(self, kind, http_status=None, retryable=True):
        super().__init__(kind)
        self.kind, self.http_status, self.retryable = kind, http_status, retryable


class Client:
    def __init__(self, base, rate, log):
        self.base, self.limiter, self.log = base.rstrip("/"), RateLimiter(rate), log
        self.stop = threading.Event()

    def get(self, path, params=None):
        """One HTTP GET. Returns (status, headers, body_text). Raises PageError for transport problems."""
        url = self.base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        self.limiter.wait()
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:
                return r.status, dict(r.headers), r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode(errors="replace")
        except (TimeoutError, OSError) as e:  # URLError, socket timeout, connection reset
            raise PageError("timeout" if "timed out" in str(e) else "network:%s" % type(e).__name__)

    def get_json_with_retry(self, path, params=None, validate=None, tag=None, max_attempts=MAX_ATTEMPTS):
        """GET + retry policy. validate(body) raises PageError if a 200 can't be trusted.
        Returns (body, attempts, raw). Raises PageError (retryable=False) after giving up."""
        attempts = n429 = 0
        last = None
        while True:
            if self.stop.is_set():
                raise PageError("stopped", retryable=False)
            t0 = time.monotonic()
            status = None
            try:
                status, headers, text = self.get(path, params)
                if status == 429:
                    n429 += 1
                    wait = float(headers.get("Retry-After", "1")) + random.uniform(0, 0.3)
                    self.limiter.backoff(wait)
                    self.log(tag, 429, "rate_limited", t0)
                    if n429 > MAX_429:
                        raise PageError("rate_limited_too_long", 429, retryable=False)
                    continue
                if status == 400 or status == 404:
                    self.log(tag, status, "client_error", t0)
                    raise PageError("http_%d" % status, status, retryable=False)  # our bug, retrying won't help
                if status != 200:
                    raise PageError("http_%d" % status, status)
                try:
                    body = json.loads(text)
                except ValueError:
                    raise PageError("bad_json", status)
                if validate:
                    validate(body)
                # success is logged by the caller in the same transaction that stores the page
                return body, attempts + 1, text, int((time.monotonic() - t0) * 1000)
            except PageError as e:
                if not e.retryable:
                    raise
                attempts += 1
                last = e
                self.log(tag, e.http_status or status, e.kind, t0)
                if attempts >= max_attempts:
                    raise PageError(last.kind, last.http_status, retryable=False)
                time.sleep(min(4.0, 0.25 * 2 ** attempts) + random.uniform(0, 0.25))


def validate_page(store, keyword, day, page, page1_total=None):
    def check(b):
        if b.get("store_id") != store:
            raise PageError("store_mismatch")          # platform served another store's shelf
        if b.get("keyword") != keyword or b.get("day") != day or b.get("page") != page:
            raise PageError("echo_mismatch")
        total = b.get("total")
        if not isinstance(total, int) or isinstance(total, bool):
            raise PageError("missing_total")           # the quiet failure: 200, empty, no total
        rows = b.get("results")
        if not isinstance(rows, list):
            raise PageError("missing_results")
        expected = max(0, min(PAGE_SIZE, total - (page - 1) * PAGE_SIZE))
        if len(rows) != expected:
            raise PageError("row_count_mismatch")
        start = (page - 1) * PAGE_SIZE + 1
        if [r.get("position") for r in rows] != list(range(start, start + expected)):
            raise PageError("positions_mismatch")
        if bool(b.get("has_next")) != (page * PAGE_SIZE < total):
            raise PageError("has_next_mismatch")
        if page1_total is not None and total != page1_total:
            raise PageError("total_changed_between_pages")
        for r in rows:
            if not r.get("product_id") or not r.get("brand") or not isinstance(r.get("in_stock"), bool) \
                    or not isinstance(r.get("sponsored"), bool):
                raise PageError("bad_row")
    return check


class Crawler:
    def __init__(self, base, db_path, workers, rate, verbose=False):
        self.db_path, self.workers = db_path, workers
        self.con = qdb.connect(db_path)
        self.wlock = threading.Lock()
        self.client = Client(base, rate, self._log)
        self.verbose = verbose
        self.counts = {"pages_ok": 0, "pages_failed": 0, "searches_done": 0}
        # Circuit breaker: once 2 pages for a store-day have failed every retry, that store-day is having an outage.
        # Further pages there get 1 attempt instead of 5, so workers don't spend minutes on a dead shelf.
        # They're stored as failed and retried on the next run.
        self.tripped = defaultdict(int)

    # --- writes: one lock, one transaction per page -------------------------------------------
    def _log(self, tag, status, outcome, t0):
        if not tag:
            return
        with self.wlock:
            self.con.execute("INSERT INTO fetch_log VALUES(?,?,?,?,?,?,?,?)",
                             (now(), *tag, status, outcome, int((time.monotonic() - t0) * 1000)))
            self.con.commit()

    def _save_ok(self, store, kw, day, page, body, attempts, raw, ms):
        with self.wlock, self.con:
            self.con.execute("INSERT INTO fetch_log VALUES(?,?,?,?,?,?,?,?)", (now(), store, kw, day, page, 200, "ok", ms))
            self.con.execute("DELETE FROM results WHERE store_id=? AND keyword=? AND day=? AND page=?",
                             (store, kw, day, page))
            self.con.executemany(
                "INSERT OR REPLACE INTO results VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                [(store, kw, day, r["position"], r["product_id"], r.get("title"), r["brand"], r.get("price"),
                  r.get("mrp"), int(r["in_stock"]), int(r["sponsored"]), page) for r in body["results"]])
            self.con.execute("INSERT OR REPLACE INTO pages VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                             (store, kw, day, page, "ok", 200, body["total"], len(body["results"]),
                              attempts, None, now(), raw))
        self.counts["pages_ok"] += 1

    def _save_failed(self, store, kw, day, page, err, attempts):
        with self.wlock, self.con:
            self.con.execute("INSERT OR REPLACE INTO pages VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                             (store, kw, day, page, "failed", err.http_status, None, None,
                              attempts, err.kind, now(), None))
        self.counts["pages_failed"] += 1

    # --- reference data --------------------------------------------------------------------------
    def load_reference(self):
        stores, *_ = self.client.get_json_with_retry("/v1/stores", validate=lambda b: b["stores"][0]["store_id"])
        kws, *_ = self.client.get_json_with_retry("/v1/keywords", validate=lambda b: b["keywords"][0]["keyword"])
        with self.wlock, self.con:
            self.con.executemany("INSERT OR REPLACE INTO stores VALUES(?,?,?,?,?)",
                                 [(s["store_id"], s["name"], s["city"], s["lat"], s["lng"]) for s in stores["stores"]])
            self.con.executemany("INSERT OR REPLACE INTO keywords VALUES(?,?)",
                                 [(k["keyword"], k["monthly_searches"]) for k in kws["keywords"]])
        return [s["store_id"] for s in stores["stores"]], [k["keyword"] for k in kws["keywords"]]

    # --- one search ------------------------------------------------------------------------------
    def crawl_search(self, store, kw, day):
        with self.wlock:
            done = {r["page"]: r["total"] for r in self.con.execute(
                "SELECT page,total FROM pages WHERE store_id=? AND keyword=? AND day=? AND status='ok'",
                (store, kw, day))}
        total = done.get(1)
        if total is None:
            try:
                body, att, raw, ms = self._fetch(store, kw, day, 1, None)
                self._save_ok(store, kw, day, 1, body, att, raw, ms)
                total = body["total"]
            except PageError as e:
                if e.kind != "stopped":
                    self._save_failed(store, kw, day, 1, e, MAX_ATTEMPTS)
                return
        n_pages = min(MAX_PAGES, -(-total // PAGE_SIZE))
        for p in range(2, n_pages + 1):
            if p in done:
                continue
            try:
                body, att, raw, ms = self._fetch(store, kw, day, p, total)
                self._save_ok(store, kw, day, p, body, att, raw, ms)
            except PageError as e:
                if e.kind == "stopped":
                    return
                self._save_failed(store, kw, day, p, e, MAX_ATTEMPTS)
        self.counts["searches_done"] += 1

    def _fetch(self, store, kw, day, page, page1_total):
        key = (store, day, page == 1)   # page-1 health and deep-page health tracked separately
        broken = self.tripped[key] >= 2
        try:
            return self.client.get_json_with_retry(
                "/v1/search", {"store": store, "keyword": kw, "day": day, "page": page},
                validate=validate_page(store, kw, day, page, page1_total), tag=(store, kw, day, page),
                max_attempts=1 if broken else MAX_ATTEMPTS)
        except PageError as e:
            if e.kind != "stopped" and e.kind.startswith("http_5"):
                with self.wlock:
                    self.tripped[key] += 1
            raise

    def todo(self, stores, kws, days):
        complete = set()
        for r in self.con.execute("""
                SELECT p.store_id, p.keyword, p.day FROM pages p
                WHERE p.page=1 AND p.status='ok' AND p.day IN (%s)
                  AND (SELECT COUNT(*) FROM pages q WHERE q.store_id=p.store_id AND q.keyword=p.keyword
                       AND q.day=p.day AND q.status='ok') >= MIN(3, (p.total + 7) / 8)""" % ",".join("?" * len(days)),
                days):
            complete.add(tuple(r))
        # Interleave stores so concurrent workers spread over the platform instead of hammering one store.
        return [(s, k, d) for d in days for k in kws for s in stores if (s, k, d) not in complete]

    def run(self, days):
        stores, kws = self.load_reference()
        work = self.todo(stores, kws, days)
        total_searches = len(stores) * len(kws) * len(days)
        if len(work) < total_searches:
            print("resuming: %d of %d searches already done" % (total_searches - len(work), total_searches), flush=True)
        print("%d searches in scope, %d already complete, %d to do" % (total_searches, total_searches - len(work), len(work)),
              flush=True)
        t0 = time.monotonic()
        with ThreadPoolExecutor(self.workers) as ex:
            futs = [ex.submit(self.crawl_search, *w) for w in work]
            for i, f in enumerate(as_completed(futs), 1):
                f.result()
                if self.client.stop.is_set():
                    continue
                if i % 100 == 0 or i == len(futs):
                    print("  %d/%d searches  pages ok=%d failed=%d  %.0fs" % (
                        i, len(futs), self.counts["pages_ok"], self.counts["pages_failed"], time.monotonic() - t0), flush=True)
        left = self.todo(stores, kws, days)
        # Sweep: one more pass over anything still incomplete, after the rest of the crawl has given flaky
        # stores time to recover. Store-days with a tripped breaker get a fresh chance too.
        if left and not self.client.stop.is_set():
            print("Sweep: retrying %d incomplete searches" % len(left), flush=True)
            self.tripped.clear()
            with ThreadPoolExecutor(self.workers) as ex:
                for f in as_completed([ex.submit(self.crawl_search, *w) for w in left]):
                    f.result()
            left = self.todo(stores, kws, days)
        if self.client.stop.is_set():
            print("Stopped after %.0fs with %d searches still incomplete. Run the same command to resume." % (
                time.monotonic() - t0, len(left)))
            return left
        print("Done in %.0fs. Incomplete searches: %d (see `python -m qs.checks`)" % (time.monotonic() - t0, len(left)))
        return left


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://127.0.0.1:8765")
    ap.add_argument("--db", default=qdb.DEFAULT_DB)
    ap.add_argument("--days", nargs="*", default=DAYS)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--rate", type=float, default=10.0, help="requests/second (server allows ~12)")
    a = ap.parse_args(argv)
    c = Crawler(a.base, a.db, a.workers, a.rate)

    def stop(*_):
        print("\nStopping: finishing in-flight pages. Run again to resume.", flush=True)
        c.client.stop.set()
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    c.run(a.days)


if __name__ == "__main__":
    sys.exit(main())
