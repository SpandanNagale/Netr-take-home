# Zepto search crawl: details

The full version behind [WRITEUP.md](WRITEUP.md). Numbers come from [checks_report.md](checks_report.md); judgment
calls are in [NOTES.md](NOTES.md).

**How we got it.** We opened zeptonow.com with Chrome DevTools, ran searches at each address and saved the network
traffic (HAR files). Search results come from one JSON API, `POST bff-gateway.zepto.com/user-search-service/api/v3/search`,
with body `{query, pageNumber, mode: "AUTOSUGGEST", intentId, userSessionId}`. It returns 30 products per page plus
`totalProductCount` and `hasReachedEnd`. Our Python code (`requests` only, no browser) calls that API directly. A browser
would be slower, harder to run every day, and would only give us the rendered page. The API also gives us stock counts,
store ids and ad flags. For every address × keyword we fetched pages 0–2 (top 90): **90/90 pages, 2,668 rows**.

**Delivery location** is set entirely by request headers: `store_id`, `store_ids`, `store_etas`,
`store_serviceability`. Each address maps to a primary "dark store" plus secondary and tertiary stores, each with an
ETA, for example Koramangala: primary 8 min, tertiary 20 min, secondary 28 min. We found the store ids in the app for
each address and copied the header values from the HAR into `stores.json`. Zepto fills each search mostly from the
primary store, with a few items from the secondary/tertiary stores (Koramangala: 776 / 72 / 44 rows). We saw the same
mix in the browser, so the CSV `store_id` is the store that actually fulfils each product (10 distinct stores).

| Address | Primary (ETA) | Secondary (ETA) | Tertiary (ETA) |
|---|---|---|---|
| Koramangala 5th Block, 560095 | 796c71f3 (8 min) | 843e630a (28 min) | 592ccd16 (20 min) |
| Whitefield (ITPL Main Road), 560066 | b4dc8d65 (6 min) | 0059ff6a (22 min; `store_etas` says -1) | 93891814 (10 min), 7ac7499f (15 min) |
| Yelahanka New Town, 560064 | 99949ff5 (11 min) | 07a6d7c0 (27 min) | 3123bc8b (15 min), 779c2c0e (21 min) |

Each response is also checked so that every product's store is one of these, and the primary store supplies the most
items. Requiring *only* the primary store (the original plan) rejected the very first real response.

**Session.** The API needs the cookies and headers of a logged-in browser: access/refresh tokens, the CSRF headers,
device and session ids, and an `aws-waf-token` from AWS WAF bot control. We copy one search request from DevTools as
cURL into `capture/session.curl` (gitignored), and the code reads it at startup. The browser also sends a per-request
`request-signature` header. We tested it with curl: a stale signature and no signature at all both got HTTP 200 with
full results, so it isn't enforced. We don't send it, and we didn't try to reverse-engineer it.

**How we checked it's right.** Every response is validated before we store it: it must have the product layout, and
every product's store must be one of the stores for that address. `checks_report.md` re-checks the whole CSV:
- all columns are filled
- positions run 1..N with no gaps or duplicates
- price is above 0 and no higher than MRP
- sponsored is yes/no
- store ids are valid for that address
- coverage is 90/90 pages
Result: 0 problems. We re-fetched 3 searches 4–8 minutes later. Organic top-10 slots were identical every time. In one
of two re-runs, 4 of the 5 sponsored slots for Koramangala/protein bar rotated (ads rotate, organic ranking doesn't).
We compared the top 8 for Koramangala/protein bar against the phone app. The prices matched, including a sponsored
tile, and 7 of the 8 products were the same, but in a different order. The missing one was a sponsored tile from
the tertiary store, which fits the ad rotation we measured above. So the product set and prices are reliable, but
the exact order of sponsored slots changes from one request to the next.

**Findings (brand: Amul).** Zepto alternates sponsored and organic tiles, so the top 10 is 50% sponsored for 9 of 10
keywords. Amul ranks #1 organic for dark chocolate and #3 for ice cream at all 3 addresses. It also buys the #1–2
sponsored slot for peanut butter, cold coffee and dark chocolate. Amul is not in the top 90 for protein bar, energy
drink, muesli or chips.

## Problems → what we did
- **Rate limits:** we sent ~1 request/s plus 0.3–0.8 s jitter from one worker. After ~30 requests Zepto started
  returning 429 (39 times in total), with no `Retry-After` header. Exponential backoff with jitter recovered every
  time within 3 tries. For a daily run we'd slow to ~2 s per request.
- **Retries / resume:** each page and its rows are saved in one SQLite transaction (`crawl.db`). A re-run skips
  finished pages. Every raw response is saved gzipped, so `--reparse` can rebuild the data after a parser fix without
  hitting Zepto.
- **Session expiry / bot checks:** a 401/403, a WAF challenge, or a 200 without results stops the crawl with a
  "re-copy session.curl" message. We never retry in a loop or try to solve a challenge.
- **Sponsored price:** sponsored tiles return an empty `price` block (0), so we use `sellingPrice` for them.
- **Pack size:** pack sizes of one product share a name (Bingo 41 g vs 75 g), so the CSV `product` column has the
  pack size appended from `productVariant.formattedPacksize`, e.g. "… Choco Almond (1 pc (50 g))".
- **Brand banners:** "Sponsored brand" banners (46) are kept out of positions and logged to `brand_ads.csv`. Some say
  only "Sponsored", so we take the most common brand among the banner's products.
- **Duplicates:** 455 products appear twice in one search, as a sponsored tile and again as an organic tile. That's
  what the shopper sees, so both are kept and counted. Pack sizes of one product share a product id, so we compare by
  variant id.
- **For a daily crawl:** refresh the token automatically with the refresh token, build an address → store map from
  coordinates, add a scheduler and alerts on coverage, 429 rate and session expiry, and a `run_date` column.

## What we couldn't get
- **Automatic address → store lookup:** those calls weren't captured, so the 3 store ids were found by hand in the app.
- **Out-of-stock products:** search never returns them (all 2,668 rows are in stock), so the "in stock" column is
  always yes.
- **Sponsored order:** sponsored slots rotate between requests, so their exact order is a snapshot of one moment.
- **Fresh logins:** login needs a phone OTP, so a person has to refresh the session when it expires.
