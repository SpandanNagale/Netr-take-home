# Checks report

Rows: 2668 across 30 searches.

## Row-level checks
All columns filled; positions contiguous 1..N per search; no duplicate positions; price > 0 and <= mrp; brand non-empty; sponsored in {yes,no}; store_id is one of the locality's serviceable stores.

**Problems: 0**

## Coverage
- Pages fetched: 90 / 90 expected (3 per search, fewer if the search ran out of results)
- Searches with 0 results: 0
- Failed / missing pages: 0
- Same product variant shown more than once in a search (kept, as on screen): 455 (455 as a sponsored tile + an organic tile, 0 repeated with the same type)
- In stock: search returned no out-of-stock items at all (outOfStock=false, availableQuantity>0 everywhere)

## Stability (page 0 re-fetched a few minutes later, top 10)
- Koramangala 5th Block, 560095 / protein bar (20:26:30 vs 20:34:51): organic slots changed 0/5, sponsored slots changed 4/5
- Whitefield (ITPL Main Road), 560066 / cold coffee (20:27:45 vs 20:34:53): organic slots changed 0/5, sponsored slots changed 0/5
- Yelahanka New Town, 560064 / ice cream (20:30:11 vs 20:35:10): organic slots changed 0/5, sponsored slots changed 0/5

## Spot-check against the app (top 8)

**Koramangala 5th Block, 560095 / protein bar**

| pos | product | brand | sponsored | price | in stock | units |
|---|---|---|---|---|---|---|
| 1 | RiteBite Max Protein 10g Protein Bar Choco Almond (1 pc (50 g)) | Max Protein | no | 78 | yes | 18 |
| 2 | RiteBite Max Protein 10g Protein Bar Choco Almond Combo (50 g X 2) | Max Protein | yes | 154 | yes | 9 |
| 3 | RiteBite Max Protein 10g Protein Bar Choco Berry (1 pack (50 g)) | Max Protein | no | 78 | yes | 8 |
| 4 | RiteBite Max Protein 10g Protein Bar Choco Classic (1 pack (50 g)) | Max Protein | yes | 78 | yes | 8 |
| 5 | SuperYou 10g Protein Wafer Bar - Chocolate (Made with Atta & Jowar. No Added Sugar. No Trans Fat.) (1 pc (40 g)) | Superyou | no | 63 | yes | 25 |
| 6 | SuperYou 10g Protein Wafer Bar - Variety Pack (Made with Atta & Jowar. No Added Sugar.) (Pack of 5) (1 pack (200 g)) | Superyou | yes | 270 | yes | 3 |
| 7 | SuperYou Mini Choco Hazelnut Wafer Protein Bar (1 pack (20 g)) | Superyou | yes | 33 | yes | 5 |
| 8 | Yoga Bar 5g Protein Bar, Dark Chocolate & Cranberry, Dates, Protein Blend, Cashew, Dark Chocolate (1 pack (25 g)) | Yoga Bar | no | 29 | yes | 13 |

**Whitefield (ITPL Main Road), 560066 / cold coffee**

| pos | product | brand | sponsored | price | in stock | units |
|---|---|---|---|---|---|---|
| 1 | Nescafe Ready to Drink Cold Coffee Can, Iced Latte (1 pc (170 ml)) | Nescafe | no | 50 | yes | 19 |
| 2 | Amul Kool Cafe Milk 'N' Coffee Tin (1 pc (200 ml)) | Amul | yes | 34 | yes | 33 |
| 3 | BRU Classic Cold Coffee Tetra Pack (1 pc (180 ml)) | Bru | no | 39 | yes | 8 |
| 4 | Amul Kool Cafe Milk Bottle (1 pc (200 ml)) | Amul | yes | 29 | yes | 7 |
| 5 | Nescafe Ready to Drink Cold Coffee, Chilled Latte, Tetra Pack (1 pc (180 ml)) | Nescafe | no | 38 | yes | 7 |
| 6 | Bru Cold Coffee Classic (1 pc (220 ml)) | Bru | yes | 84 | yes | 5 |
| 7 | Bru Cold Coffee Hazelnut (1 pc (220 ml)) | Bru | yes | 84 | yes | 8 |
| 8 | Amul Kool Cafe Milk 'N' Coffee Tin (1 pc (200 ml)) | Amul | no | 35 | yes | 33 |

**Yelahanka New Town, 560064 / ice cream**

| pos | product | brand | sponsored | price | in stock | units |
|---|---|---|---|---|---|---|
| 1 | Dairy Day Triple Bar Chocolate Ice Cream Stick (1 pc (70 ml)) | Dairy Day | no | 39 | yes | 62 |
| 2 | Dairy Day Brownie Choco Fudge Ice cream Tub (1 pc (500 ml)) | Dairy Day | yes | 188 | yes | 5 |
| 3 | Amul Aamras Kulfi Ice Cream Stick (1 pc (60 ml)) | Amul | no | 20 | yes | 34 |
| 4 | Dairy Day Belgian Chocochip Ice Cream Tub (1 pc (500 ml)) | Dairy Day | yes | 188 | yes | 3 |
| 5 | Dairy Day Nutty Bar Ice Cream Stick (1 pc (65 ml)) | Dairy Day | no | 24 | yes | 24 |
| 6 | Hangyo Chocolate Treat Ice cream Tub (1 pack (500 ml)) | Hangyo | yes | 110 | yes | 8 |
| 7 | Dairy Day Butterscotch Ice Cream Tub (1 pc (700 ml)) | Dairy Day | yes | 157 | yes | 4 |
| 8 | Amul Gold Mango Duetz Ice Cream Stick (1 pc (60 ml)) | Amul | no | 20 | yes | 44 |

## Summary

**% sponsored by keyword (all 3 localities pooled)**

| keyword | top 10 | top 30 |
|---|---|---|
| protein bar | 50% | 50% |
| peanut butter | 50% | 50% |
| greek yogurt | 50% | 43% |
| cold coffee | 50% | 50% |
| energy drink | 50% | 50% |
| dark chocolate | 50% | 50% |
| muesli | 50% | 50% |
| ice cream | 50% | 50% |
| chips | 50% | 50% |
| paneer | 47% | 17% |

**Amul: best position (organic / sponsored), blank = not in the top 90**

| keyword | Koramangala 5th Block, 560095 | Whitefield (ITPL Main Road), 560066 | Yelahanka New Town, 560064 |
|---|---|---|---|
| protein bar |  |  |  |
| peanut butter | 66 / 2 | 10 / 2 | 10 / 1 |
| greek yogurt | 12 / 77 | 12 / 70 | 10 / 74 |
| cold coffee | 8 / 2 | 8 / 2 | 8 / 2 |
| energy drink |  |  |  |
| dark chocolate | 1 / 2 | 1 / 2 | 1 / 2 |
| muesli |  |  |  |
| ice cream | 3 /  | 3 /  | 3 /  |
| chips |  |  |  |
| paneer | 4 /  | 4 /  | 23 /  |

- In-stock rate: 100% (2668/2668)
- Distinct stores: 10
  - Koramangala 5th Block, 560095: 796c71f3… 776, 843e630a… 72, 592ccd16… 44
  - Whitefield (ITPL Main Road), 560066: b4dc8d65… 799, 0059ff6a… 68, 93891814… 14
  - Yelahanka New Town, 560064: 99949ff5… 828, 07a6d7c0… 58, 3123bc8b… 7, 779c2c0e… 2
- Brand banner ads (not in positions): 46; top: Max Protein 6, Pintola 5, Fabelle 5, Yoga Bar 3, Sleepy Owl 3, Red Bull 3
