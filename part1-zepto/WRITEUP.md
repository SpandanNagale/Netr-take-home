# Zepto crawl: write-up

**Endpoint.** DevTools on zeptonow.com showed that search calls one JSON API:
`POST bff-gateway.zepto.com/user-search-service/api/v3/search` (30 products per page). Our Python code calls it
directly: more reliable daily than a browser, and it returns stock, store ids and ad flags. 90/90 pages, 2,668 rows.

**Location** is set purely by store headers. Each address has a primary dark store plus secondary and tertiary stores,
each with an ETA. Results mix all three, so `store_id` is the store that fulfils each product.

**Session.** We use the cookies and CSRF headers copied from a logged-in browser, plus an AWS WAF token.
The browser also sends a `request-signature` header. It isn't enforced (stale or missing still returns full
results), so we skip it; we didn't reverse-engineer it.

**Checks.** Responses are validated; `checks_report.md` re-checks every row (filled columns, contiguous
positions, price ≤ MRP, valid stores): 0 problems. Re-fetching 3 searches minutes later, organic top-10 slots never
changed and sponsored slots sometimes rotated.
We compared the top 8 for Koramangala/protein bar against the phone app. The prices matched, including a sponsored
tile, and 7 of the 8 products were the same, but in a different order. The missing one was a sponsored tile from
the tertiary store, which fits the ad rotation we measured above. So the product set and prices are reliable, but
the exact order of sponsored slots changes from one request to the next.

**Finding.** The top 10 is 50% sponsored for 9 of 10 keywords. Amul ranks #1 organic for dark chocolate, buys the #1–2
sponsored slot for peanut butter and cold coffee, and doesn't appear for protein bar, energy drink, muesli or chips.

**Problems → fixes**
- 429s with no `Retry-After` → backoff with jitter; every page succeeded.
- Interruptions → SQLite checkpoint; re-runs resume.
- Session expiry or a WAF challenge → stop with a clear message; never bypass.
- Sponsored tiles have an empty price → use `sellingPrice` (matches the app).

**Couldn't get:** an automatic address → store lookup (done by hand); out-of-stock items (search hides them); fresh
logins (phone OTP).

More detail: [DETAILS.md](DETAILS.md).
