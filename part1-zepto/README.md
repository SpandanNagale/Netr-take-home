# Part 1: Zepto search crawler

Collects Zepto search results (top 90 per search) for 3 Bengaluru addresses x 10 keywords by calling
Zepto's own search API (`bff-gateway.zepto.com/user-search-service/api/v3/search`). Python 3.10+, `requests` only.

## Run

```
pip install requests
# put a logged-in "Copy as cURL (bash)" of a search request in capture/session.curl
python run.py           # crawl (resumes where it stopped), stability re-fetch, CSV + checks
python run.py --check   # rebuild CSV + checks from crawl.db, no network
python run.py --reparse # re-parse raw/ into crawl.db after a parser change, then checks, no network
```

Exit code 0 = all checks passed, 1 = checks found problems (see `checks_report.md`), 2 = session expired.
If the session expires, re-copy the cURL into `capture/session.curl` and run again. Finished pages are skipped.
To re-crawl from scratch (e.g. tomorrow), delete `crawl.db`.

## Files

| | |
|---|---|
| `run.py` | entry point |
| `zepto/session.py` | parses `capture/session.curl` into headers + cookies |
| `zepto/client.py` | HTTP: ~1 req/s + jitter, retries (429 Retry-After, 5xx/timeout backoff), validation, session-expiry stop |
| `zepto/crawl.py` | locality x keyword x page loop, SQLite checkpoint (`crawl.db`), raw gz saves, stability re-fetch, raw samples |
| `zepto/parse.py` | response -> CSV rows, brand-ad rows |
| `zepto/checks.py` | builds the CSVs, data checks, `checks_report.md` |
| `stores.json` | store headers per locality (sets delivery location) |
| `keywords.json` | the 10 keywords |
| `zepto_search_results.csv` | **deliverable** |
| `brand_ads.csv` | sponsored-brand banners (not counted in positions) |
| `checks_report.md` | checks + summary numbers |
| `raw_samples/` | 6 scrubbed responses (product grids trimmed to 2 items) |
| `WRITEUP.md` | how we got the data, how we checked it (half a page) |
| `DETAILS.md` | the long version: stores, checks, problems -> fixes |
| `NOTES.md` | judgment calls |

`capture/`, `raw/` (every raw response, gzipped) and `crawl.db` are gitignored: they contain session tokens or
are bulky.
