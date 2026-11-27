# Notes: judgment calls and changes of mind

## 26 Nov 2026: first test request (protein bar, Koramangala, page 0)

1. **Store check relaxed.** The plan said to reject any response where `productResponse.storeId != store_id we sent`.
   The first real request failed that check 5 times: 29 items from the primary store `796c71f3…`, 1 from `592ccd16…`.
   The browser HARs show the same pattern, so this is how the app works: Zepto fills a search from the primary store
   plus the SECONDARY/TERTIARY stores listed in the `store_serviceability` header. In the HARs, Koramangala pages 1-2 have 4-8 non-primary items.
   New rule: every product's storeId must be one of that locality's serviceable stores (keys of `store_serviceability`
   plus `store_ids`), and the primary store must supply the most items. A response for the wrong location would
   still fail. The CSV `store_id` is the per-product fulfilling store, as the brief asks.
   The data check changes the same way: "store_id in the locality's serviceable stores" (not only the primary).

2. **Price on sponsored items.** `price.sp` is 0 (and `price.mrp` is 0) on every sponsored tile; `sellingPrice` and
   `mrp` are filled in. So `price = price.sp` if it's non-zero, otherwise `sellingPrice`. To check on the phone:
   what price does the app show on a sponsored tile?

## 26 Nov 2026: full crawl and checks

3. **Sponsored price confirmed.** Phone shows ₹154 for the sponsored RiteBite Choco Almond Combo, same as the
   `sellingPrice` fallback.

4. **429s.** At 1 req/s + jitter, Zepto started returning 429 after the first locality (~30 requests): 39 times in total,
   never with a Retry-After header. Backoff recovered every time. I left the pace at ~1.3-1.8 s rather than slowing
   down, because it worked and the brief asked for ~1/s. For a real daily run I'd go to ~2 s.

5. **product_id = variant id, not product.id.** I first used `product.id` for de-dup/stability. Pack sizes of the same
   product (Bingo 41 g vs 75 g) share it, which made 39 "duplicates" look like a bug. Switched to `productVariant.id`.
   After that, every repeat (455) is a sponsored tile + an organic tile of the same item. Kept both: the brief says to
   count sponsored and organic together, as on screen.

6. **Brand ads that only say "Sponsored".** Some banners have no brand in the subtitle; I take the most common brand
   among the banner's products instead (all Crax for the chips banner).

7. **Added `--reparse`.** Not in the plan. Added after (5) so parser fixes re-use `raw/` instead of re-crawling. It's ~15 lines.

8. **Stability was run twice.** First at 3-4 min later (comparing product.id): 0 changes. After the variant-id fix
   I re-ran it (5-8 min later): organic still 0 changes, but Koramangala/protein bar sponsored slots changed 4/5.
   The report shows the second run.

9. **Out of stock never appears.** All 2,668 rows have outOfStock=false and availableQuantity>0. The column is
   correct but uninformative; search simply hides OOS items.

10. **Pack size is missing from the CSV columns.** The brief fixes the columns, so `product` is the name only and two
    pack sizes look identical apart from price. Pack size is in crawl.db. Option: append it to the product name.

11. **Phone spot-check (Koramangala / protein bar, top 8).** Prices match. 7 of 8 products are the same but the order differs.
    Missing on the phone: "SuperYou Mini Choco Hazelnut Wafer Protein Bar", our #7: a sponsored tile from the
    tertiary store. Likely ad rotation (the stability re-fetch saw 4/5 sponsored slots change in this exact search).
    Takeaway for the write-up: product set and prices are reliable; exact sponsored order is a snapshot.
12. **Pack size: changed my mind.** First left out ("not necessary"), then added in the final polish: `product` is now
    "<name> (<productVariant.formattedPacksize>)", e.g. "… Choco Almond (1 pc (50 g))". Same 11 columns; rebuilt
    with `--reparse` (no new requests), checks still 0 problems.
13. **WRITEUP.md cut to ~350 words**; everything else moved to DETAILS.md.
