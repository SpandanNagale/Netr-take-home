"""HTTP to Zepto's search API: one polite worker, retries, response validation."""
import json
import random
import time
from collections import Counter
import uuid
from datetime import datetime, timedelta, timezone

import requests

from .parse import grid_products
from .session import load_session

URL = "https://bff-gateway.zepto.com/user-search-service/api/v3/search"
IST = timezone(timedelta(hours=5, minutes=30))
MAX_TRIES = 5
EXPIRED_MSG = "Session expired: re-copy a logged-in search request as cURL into capture/session.curl and re-run"


class SessionExpired(Exception):
    """Stop the crawl. Never retried, never bypassed."""


class BadResponse(Exception):
    """A 200 that fails validation (e.g. wrong store). Retried."""


def _is_waf_challenge(r: requests.Response) -> bool:
    # AWS WAF answers a challenge/captcha with 202/405 + x-amzn-waf-action, and an HTML page.
    return ("x-amzn-waf-action" in {k.lower() for k in r.headers}
            or r.status_code in (202, 405)
            or "text/html" in r.headers.get("content-type", ""))


def serviceable_stores(store_headers: dict) -> set[str]:
    """Primary + secondary + tertiary stores Zepto may fill this location from."""
    return set(json.loads(store_headers["store_serviceability"])["data"]) | set(store_headers["store_ids"].split(","))


def validate(data: dict, store_headers: dict) -> None:
    if "layout" not in data:
        raise SessionExpired(EXPIRED_MSG)  # 200 without layout = logged-out shell response
    products = grid_products(data)
    if not products and not (data.get("hasReachedEnd") and data.get("totalProductCount", 0) == 0):
        raise BadResponse("no PRODUCT_GRID items")
    # The app itself mixes in a few items from the secondary/tertiary stores (seen in the HARs),
    # so we accept any serviceable store, but the primary must supply the most items.
    stores = Counter(p.get("storeId") for p in products)
    wrong = set(stores) - serviceable_stores(store_headers)
    if wrong:
        raise BadResponse(f"storeId not serviceable here: {sorted(wrong)}")
    if stores and stores.most_common(1)[0][0] != store_headers["store_id"]:
        raise BadResponse(f"primary store is not the main source: {dict(stores)}")


class Client:
    def __init__(self, min_interval: float = 1.0):
        headers, cookies = load_session()
        self.http = requests.Session()
        self.http.headers.update(headers)
        self.http.cookies.update(cookies)
        self.session_id = headers.get("session_id", "")
        self.min_interval = min_interval
        self._last = 0.0

    def _wait(self):
        # ~1 req/s plus 0.3-0.8 s jitter, measured from the previous request.
        gap = self.min_interval + random.uniform(0.3, 0.8)
        time.sleep(max(0.0, self._last + gap - time.monotonic()))
        self._last = time.monotonic()

    def search(self, store_headers: dict, query: str, page: int) -> tuple[dict, str, int]:
        """Return (json, crawled_at ISO+05:30, http_status). Raises SessionExpired or the last error."""
        body = {"query": query, "pageNumber": page, "mode": "AUTOSUGGEST",
                "intentId": str(uuid.uuid4()), "userSessionId": self.session_id}
        last_err = None
        for attempt in range(1, MAX_TRIES + 1):
            self._wait()
            rid = str(uuid.uuid4())
            headers = {**store_headers, "request_id": rid, "requestid": rid}
            crawled_at = datetime.now(IST).isoformat(timespec="seconds")
            backoff = min(60, 2 ** attempt) + random.uniform(0, 1)
            try:
                r = self.http.post(URL, json=body, headers=headers, timeout=20)
            except requests.RequestException as e:
                last_err = e
                print(f"    network error ({type(e).__name__}), retry {attempt}/{MAX_TRIES} in {backoff:.0f}s")
                time.sleep(backoff)
                continue

            if r.status_code in (401, 403) or _is_waf_challenge(r):
                raise SessionExpired(f"{EXPIRED_MSG} (HTTP {r.status_code})")
            if r.status_code == 429:
                ra = r.headers.get("Retry-After")
                wait = float(ra) if ra and ra.isdigit() else backoff
                last_err = BadResponse("HTTP 429")
                print(f"    429 rate limited, waiting {wait:.0f}s ({'Retry-After' if ra else 'backoff'})")
                time.sleep(wait)
                continue
            if r.status_code >= 500:
                last_err = BadResponse(f"HTTP {r.status_code}")
                print(f"    HTTP {r.status_code}, retry {attempt}/{MAX_TRIES} in {backoff:.0f}s")
                time.sleep(backoff)
                continue
            if r.status_code != 200:
                raise BadResponse(f"HTTP {r.status_code}")  # unexpected 4xx: retrying won't help

            try:
                data = r.json()
                validate(data, store_headers)
            except (ValueError, BadResponse) as e:
                last_err = e
                print(f"    invalid response ({e}), retry {attempt}/{MAX_TRIES} in {backoff:.0f}s")
                time.sleep(backoff)
                continue
            return data, crawled_at, r.status_code
        raise last_err
