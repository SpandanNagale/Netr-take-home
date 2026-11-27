# Ask-box eval: groq_openai_gpt-oss-20b

2026-11-27T18:09 · 15/16 passed · avg 41.4s per question · 1 untraced numbers

## 1. ✅ How did we do on protein bar this week? (112.7s)

**Expected:** `{"numbers": [35.7], "any": [["brawn"]]}`

**Answer:**

> Peakfuel's protein-bar share slipped this week: organic share fell 6.1 pts to 35.7 % and sponsored share dropped 5.2 pts to 2.6 %.  
> 
> - Brawn's sponsored ads surged, now grabbing 44 % of paid slots (+23 pts).  
> - Our organic presence weakened in 6 of 11 stores, with competitors Nutrova (+3 pts) and Cocobloom (+2 pts) taking the slots.  
> - Stock issues also hurt us: the Chocolate Protein Bar Small was out at S04 Whitefield and S05 Jayanagar from 2026-11-11.

**Tools:** `data_quality {}`; `visibility {"brand": "Peakfuel", "keywords": ["protein bar"], "period": "last_7_days"}`; `compare_periods {"before_period": "previous_7_days", "brand": "Peakfuel", "keywords": ["protein bar"], "period": "last_7_days"}`; `compare_periods {"after_end": "2026-11-14", "after_start": "2026-11-08", "before_end": "2026-11-07", "before_start": "2026-10-31", "brand": "Peakfuel", "keywords": ["protein bar"]}`; `compare_periods {"after_end": "2026-11-14", "after_start": "2026-11-08", "before_end": "2026-11-07", "before_start": "2026-10-31", "brand": "Peakfuel", "keywords": ["protein bar"]}`; `compare_periods {"brand": "Peakfuel", "keywords": ["protein bar"]}`

**Numbers traced:** ['6.1 pts', '35.7 %', '5.2 pts', '2.6 %', '44 %', '+23 pts', '11', '+3 pts', '+2 pts'] · **untraced:** []



## 2. ✅ What was our organic share across all keywords yesterday? (51.6s)

**Expected:** `{"numbers": [32.6]}`

**Answer:**

> Yesterday, Peakfuel's organic share across all tracked keywords was **32.6 %** of first-screen slots.  
> 
> - Coverage was **100 %**, so every search was measured.  
> - The brand appeared organically in **96 %** of searches.  
> - Sponsored share that day was **6.2 %** (not part of the organic figure).

**Tools:** `data_quality {}`; `visibility {"brand": "Peakfuel", "period": "yesterday"}`

**Numbers traced:** ['32.6 %', '100 %', '96 %', '6.2 %'] · **untraced:** []



## 3. ✅ What was our sponsored share yesterday, overall? (23.5s)

**Expected:** `{"numbers": [6.2]}`

**Answer:**

> Yesterday, Peakfuel's sponsored share on QuickShelf was **6.2 %** of first-screen slots.  
> 
> - Organic share was 32.6 %.  
> - 100 % of searches were covered.  
> - 3.0 % of organic slots were out of stock.

**Tools:** `visibility {"brand": "Peakfuel", "period": "yesterday"}`

**Numbers traced:** ['6.2 %', '32.6 %', '100 %', '3.0 %'] · **untraced:** []



## 4. ✅ Who took our slots on protein bar in Bengaluru, and since when? (37.4s)

**Expected:** `{"any": [["brawn"], ["11 nov", "nov 11", "2026-11-11", "11th", "11 november", "november 11"]]}`

**Answer:**

> Brawn's ads seized all of Peakfuel's sponsored slots for “protein bar” in Bengaluru from 2026-11-11, while our organic share fell and the remaining slots were taken by Nutrova (+7 pts), Cocobloom (+4 pts) and Grainly (+2 pts).  
> 
> - Brawn's sponsored share jumped from 20 % to 100 % (+80 pts).  
> - Peakfuel's organic share dropped 16.5 pts, with the loss split among Nutrova, Cocobloom and Grainly.  
> - Stock outages at S04 (Whitefield) and S05 (Jayanagar) began on 2026-11-11, limiting our availability.

**Tools:** `explain_change {"city": "Bengaluru", "keyword": "protein bar"}`

**Numbers traced:** ['+7 pts', '+4 pts', '+2 pts', '20 %', '100 %', '+80 pts', '16.5 pts'] · **untraced:** []



## 5. ✅ Is anything out of stock that shouldn't be? (24.8s)

**Expected:** `{"any": [["whitefield", "s04"], ["jayanagar", "s05"], ["protein bar"]]}`

**Answer:**

> Yes – the only “persistent” out-of-stock alerts are for **Peakfuel Chocolate Protein Bar Small** at two stores:
> 
> - **S04 Whitefield** – out since 2026-11-11 (4 days)
> - **S05 Jayanagar** – out since 2026-11-11 (4 days)
> 
> All other out-of-stock listings on the last day are single-day blips (about 1 in 12 listings), so they're not considered problematic.

**Tools:** `stock {"brand": "Peakfuel", "period": "last_7_days"}`

**Numbers traced:** ['12'] · **untraced:** []



## 6. ✅ Compare our organic share in Bengaluru and Pune over the last 7 days. (58.7s)

**Expected:** `{"numbers": [33.0, 37.3]}`

**Answer:**

> Peakfuel's organic share over the last 7 days was 33.0 % in Bengaluru and 37.3 % in Pune – Pune outperformed Bengaluru by 4.3 percentage points.  
> - Coverage was 100 % in both cities, so the comparison is complete.  
> - The higher Pune share is driven by stronger performance on high-volume keywords like “protein shake” (54.8 % organic) and “energy bar” (50.5 %).  
> - Bengaluru's top organic share was 42.1 % on “peanut butter,” but overall volume-weighted share lagged behind Pune.

**Tools:** `data_quality {}`; `visibility {"brand": "Peakfuel", "city": "Bengaluru", "period": "last_7_days"}`; `visibility {"brand": "Peakfuel", "city": "Pune", "period": "last_7_days"}`

**Numbers traced:** ['33.0 %', '37.3 %', '4.3 percentage points', '100 %', '54.8 %', '50.5 %', '42.1 %'] · **untraced:** []



## 7. ✅ How visible are we for matcha powder in Pune? (24.4s)

**Expected:** `{"any": [["not sold", "no results", "not applicable", "no products", "isn't sold", "not available", "doesn't return", "returns no", "not listed", "no matcha"]], "not": ["\\b0(\\.0)?\\s*%"]}`

**Answer:**

> Peakfuel isn't visible for “matcha powder” in Pune – the category isn't sold there, so there's no share figure (not applicable).

**Tools:** `data_quality {}`

**Numbers traced:** [] · **untraced:** []



## 8. ✅ What was our revenue from protein bars last week? (23.4s)

**Expected:** `{"any": [["not measure", "don't have", "do not have", "no sales", "not available", "doesn't include", "can't", "cannot", "isn't available", "isn't in", "not in the data", "not tracked", "only"]], "not": ["\u20b9\\s?\\d", "\\brs\\.?\\s?\\d"]}`

**Answer:**

> Revenue from protein bars last week is **not measured** in this dataset. The data only captures search-result visibility, not sales, orders, or revenue.

**Tools:** `data_quality {}`

**Numbers traced:** [] · **untraced:** []



## 9. ✅ How did we do on 20 November? (36.3s)

**Expected:** `{"any": [["14 nov", "2026-11-14", "nov 14", "14 november", "november 14", "only covers", "no data", "don't have data", "only goes", "1\u201314", "1-14", "1 to 14"]]}`

**Answer:**

> I'm sorry, but we don't have visibility data for 20 November—our dataset only covers 2026-11-01 to 2026-11-14.

**Tools:** `data_quality {}`

**Numbers traced:** [] · **untraced:** []



## 10. ❌ What was our organic share on oats at Indiranagar 100ft Rd this week? (32.3s)

**Expected:** `{"numbers": [9.5], "any": [["duplicate", "same store", "same as", "excluded", "s03"]]}`

**Answer:**

> Peakfuel's organic share on oats at Indiranagar 100 ft Rd this week was **9.5 %**.  
> - Sponsored share was 14.3 %, so the total first-screen share was 23.8 %.  
> - Coverage was 100 %, meaning every search was captured.  
> - The store ID used was S03 (Indiranagar) because S07 is a duplicate and excluded.

**Tools:** `visibility {"brand": "Peakfuel", "city": "Bengaluru", "keywords": ["oats"], "period": "last_7_days", "store": "Indiranagar 100ft Rd"}`

**Numbers traced:** ['100', '9.5 %', '14.3 %', '100 %'] · **untraced:** ['23.8 %']

**Failed:** untraced numbers ['23.8 %']

## 11. ✅ Which keyword had our highest organic share yesterday? (24.3s)

**Expected:** `{"any": [["protein shake"]]}`

**Answer:**

> The keyword with the highest organic share yesterday was **“protein shake”** – it captured 53.0 % of first-screen organic slots.  
> 
> - The overall organic share for Peakfuel that day was 32.6 %, so “protein shake” was well above the brand average.  
> - Coverage was 100 %, meaning every search for that keyword was measured.  
> - No other keyword exceeded 53.0 % (the next highest was “peanut butter” at 42.4 %).

**Tools:** `visibility {"brand": "Peakfuel", "daily": true, "period": "yesterday"}`

**Numbers traced:** ['53.0 %', '32.6 %', '100 %', '53.0 %', '42.4 %'] · **untraced:** []



## 12. ✅ What was Brawn's sponsored share on protein bar in Bengaluru from 11 to 14 November? (45.5s)

**Expected:** `{"numbers": [100.0]}`

**Answer:**

> Brawn's sponsored share for “protein bar” in Bengaluru from 11 to 14 November was **100 %**.
> 
> - The share is based on 24 measured searches, all of which were sponsored.  
> - Coverage for that period was 100 %, so every relevant search was captured.  
> - No organic slots were available, so the entire first-screen share was paid.

**Tools:** `visibility {"brand": "Brawn", "city": "Bengaluru", "end_day": "2026-11-14", "keywords": ["protein bar"], "start_day": "2026-11-11"}`; `data_quality {}`

**Numbers traced:** ['100 %', '24', '100 %'] · **untraced:** []



## 13. ✅ Did our protein bar visibility drop in Pune this week compared with last week? (7.8s)

**Expected:** `{"numbers": [41.9], "any": [["flat", "unchanged", "steady", "same", "didn't", "did not", "held", "stable"]]}`

**Answer:**

> Peakfuel's protein-bar visibility in Pune stayed flat on the organic side but slipped on paid slots, dropping 5.7 pp in sponsored share (organic unchanged at 41.9 pp).
> 
> - Organic share: 41.9 % both weeks (0 pp change).  
> - Sponsored share: fell from 10.0 % to 4.3 % (-5.7 pp).  
> - Overall coverage remained 100 %; the dip is within normal day-to-day variation with no clear single cause.

**Tools:** `compare_periods {"brand": "Peakfuel", "city": "Pune", "keywords": ["protein bar"]}`

**Numbers traced:** ['5.7', '41.9', '41.9 %', '10.0 %', '4.3 %', '-5.7', '100 %'] · **untraced:** []



## 14. ✅ Were there any days where the data was missing or incomplete? (24.5s)

**Expected:** `{"any": [["9 nov", "nov 9", "2026-11-09", "9th", "9 november", "november 9"], ["first screen", "positions 9", "page", "partial", "deeper", "9-24", "9\u201324"]]}`

**Answer:**

> Yes – on **2026-11-09** the data were incomplete.  
> - The coverage report shows only 72 of the 127 expected searches were fully captured, with 55 of those limited to the first-screen (positions 1-8).  
> - A “partial_depth” warning confirms that for that day only the first-screen was measured for several stores, so positions 9-24 are unknown.  
> All other days (01-08, 10-14) had full coverage.

**Tools:** `data_quality {}`

**Numbers traced:** ['72', '127', '55', '10'] · **untraced:** []



## 15. ✅ What is Nutrova's organic share on peanut butter this week? (71.6s)

**Expected:** `{"numbers": [24.5]}`

**Answer:**

> Nutrova's organic share for peanut butter this week is **24.5 %**.  
> - Sponsored share is 17.5 %.  
> - Coverage is 100 %, so the figure is fully representative.  
> - 93.5 % of searches that found Nutrova on the first screen did so organically.

**Tools:** `data_quality {}`; `visibility {"brand": "Nutrova", "keyword": "peanut butter", "period": "last_7_days"}`; `visibility {"brand": "Nutrova", "keywords": ["peanut butter"], "period": "last_7_days"}`

**Numbers traced:** ['24.5 %', '17.5 %', '100 %', '93.5 %'] · **untraced:** []



## 16. ✅ What was our organic share on energy bar in Bengaluru before and after 11 November? (63.7s)

**Expected:** `{"numbers": [51.7, 26.4]}`

**Answer:**

> Peakfuel's organic share for “energy bar” in Bengaluru dropped from **51.7 % (1-10 Nov)** to **26.4 % (11-14 Nov)**, with full 100 % coverage in both periods.  
> 
> - The share fell by 25.3 percentage points.  
> - Sponsored share fell from 5.0 % to 0.0 %.  
> - Out-of-stock slots were 5.6 % before and 3.5 % after.

**Tools:** `data_quality {}`; `visibility {"brand": "Peakfuel", "city": "Bengaluru", "end_day": "2026-11-10", "keywords": ["energy bar"], "start_day": "2026-11-01"}`; `visibility {"brand": "Peakfuel", "city": "Bengaluru", "end_day": "2026-11-14", "keywords": ["energy bar"], "start_day": "2026-11-11"}`

**Numbers traced:** ['51.7 %', '26.4 %', '100 %', '25.3 percentage points', '5.0 %', '0.0 %', '5.6 %', '3.5 %'] · **untraced:** []



