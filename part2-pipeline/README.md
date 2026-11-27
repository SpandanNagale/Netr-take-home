# Peakfuel on QuickShelf: crawl → checks → morning page → ask-box

Part 2 of the Netr Founding Engineer take-home. Python 3.10+, **standard library only**. No `pip install`.

## Run it

```bash
# terminal 1: the platform
python quickshelf_mock.py

# terminal 2: the pipeline
python run.py crawl        # ~11 min for 2,016 searches (~5,700 pages) at 10 req/s. Ctrl+C or kill -9 any time; run again to resume.
python run.py checks       # what can be trusted, what wasn't measured
export QS_LLM=anthropic ANTHROPIC_API_KEY=...   # or QS_LLM=ollama (local, no key); see "Model" below
python run.py serve        # http://127.0.0.1:8000
```

On Windows PowerShell, set variables with `$env:QS_LLM="anthropic"; $env:ANTHROPIC_API_KEY="..."` instead of `export`.
Or put `KEY=value` lines in a `.env` file next to `run.py` (git-ignored; real environment variables win). Tested on Linux
and on Windows 11 (Python 3.11), including the folder name with an em-dash.

Without a model the page still works; the ask-box says how to configure one.

`python run.py all` does all three in one go. Proof that it's right:

```bash
python run.py verify           # stored data and every metric vs. the mock's own generator
python eval/test_resume.py     # kill -9 the crawler 4 times mid-run, restart, check nothing is lost or doubled
python run.py evals            # 16 plain-English questions to the ask-box, graded against ground truth
```

**Model.** The ask-box works with a local model or any of several free hosted ones. Pick one with `QS_LLM`; keys are read
from the environment and never written to disk:

| `QS_LLM` | Key | Default model (`QS_MODEL` to override) |
|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-sonnet-5-5` |
| `openai` (or any OpenAI-compatible server via `OPENAI_BASE_URL`) | `OPENAI_API_KEY` | `gpt-4.1-mini` |
| `ollama` (local, free, private) | none; `OLLAMA_BASE_URL` defaults to `http://localhost:11434` | `qwen3:8b` (`ollama pull qwen3:8b`) |
| `gemini` | `GEMINI_API_KEY` | `gemini-2.5-flash` |
| `groq` | `GROQ_API_KEY` | `openai/gpt-oss-120b` |
| `openrouter` | `OPENROUTER_API_KEY` | none; set a model id that supports tools |

**With your own key:** `QS_LLM=anthropic ANTHROPIC_API_KEY=... python run.py serve` (or `QS_LLM=openai OPENAI_API_KEY=...`).
`QS_MODEL=...` picks a different model on any provider.

**Local model:** Ollama's default context is 4,096 tokens, and the tool definitions alone take ~2,400. Start Ollama with a
bigger window or answers degrade silently (the model "describes" tool calls instead of making them):
`OLLAMA_CONTEXT_LENGTH=16384 ollama serve` (PowerShell: `$env:OLLAMA_CONTEXT_LENGTH=16384; ollama serve`). qwen3:8b then uses ~7.5 GB of VRAM.

Everything except `anthropic` goes through the OpenAI-compatible chat-completions API with tool calling, so swapping
models changes no code. Free tiers rate-limit, so 429s are retried with backoff (a daily-quota 429 fails fast with a clear message).
Results per model are in `eval/results/`.

## What the page says this morning (data to 14 Nov)

> **We're losing 'protein bar' in Bengaluru since 11 Nov: organic share 41% → 24%.**
> - Brawn ads: they now hold 100% of sponsored slots (+80 pts)
> - our organic share fell 17 pts, in 6 of 6 stores; the slots went to Nutrova, Cocobloom, Grainly
> - our stock: Peakfuel Chocolate Protein Bar Small has been out at Whitefield and Jayanagar since 11 Nov (still listed, but can't be bought there)

Below that: yesterday's organic/sponsored share against the same day last week, a daily chart of that keyword and city
(us vs. Brawn, organic vs. sponsored), both cities over 14 days, where we lost and gained ground this week with causes,
stock alerts, a per-keyword table, and a "what was and wasn't measured" section. The ask-box sits alongside.

## How it fits together

```
quickshelf_mock.py ──HTTP──▶ qs/crawler.py ──▶ data/quickshelf.db (SQLite)
                                                │  pages (raw JSON, status, error) · results · fetch_log
                                                ▼
                                    qs/checks.py ──▶ search_coverage · excluded_stores · quality_issues · clean_results view
                                                ▼
                                    qs/metrics.py   (the ONE place numbers are defined)
                                       │                     │
                              qs/server.py (page)     qs/tools.py ◀── qs/ask.py (LLM tool-calling + number tracing)
eval/  ground_truth.py (independent re-implementation from the generator) · verify_crawl · verify_metrics
       run_ask_evals.py · test_resume.py · fake_llm.py
```

## Main choices, and why

**Crawler**
- **The unit of resume is a page, committed in one transaction with its rows.** Killing the process at any moment loses at
  most the requests in flight. A page is never half-written, and nothing already stored is fetched again (`test_resume.py` checks both).
  A restart retries everything not `ok`, including pages that failed last time, because a failure yesterday may succeed today.
- **A 200 isn't trusted by itself.** A page is accepted only if it echoes the store, keyword, day and page we asked for,
  carries an integer `total`, and has exactly the rows and positions that `total` implies, with consistent `has_next`. This
  catches the platform's silent failure (200 OK, empty, no `total`; ~220–240 per full crawl) and keeps it apart from a real
  empty search (`total: 0`). It would also catch a response served for a different store.
- **Rate limiting.** A client-side token bucket at 10 req/s keeps us under the server's 12, so a full crawl sees zero 429s.
  If one does arrive, `Retry-After` pauses *all* workers, because a 429 means everyone is going too fast, not just one thread.
- **Retries** use exponential backoff with jitter, 5 attempts. The client timeout is 4s: a healthy response takes
  milliseconds, and the slow store (Baner) sometimes hangs for 8s, so a fresh request is cheaper than waiting.
- **Circuit breaker per store-day.** On 9 Nov, pages 2–3 at five Bengaluru stores always return 502. Once two pages there
  exhaust their retries, further deep pages at that store-day get one attempt each, are stored as failed, and are tried
  again next run. Without this, 8 workers spent minutes retrying a dead shelf.
- **A sweep pass at the end** retries anything still incomplete, once the flaky store has had time to recover. In one
  full run, a Baner search timed out on all 5 attempts. Checks flagged it "not measured", and the next run filled it in.
- **Standard library only**, like the mock, so it runs anywhere with Python 3.10.

**Storage.** SQLite in WAL mode: one file, transactional, zero setup, and plenty for ~40k listings. Raw responses are kept
next to the parsed rows, so any number can be traced back to what the platform actually sent.

**Checks.** These run on the data, with no store IDs or dates hard-coded:
- Every search ends in one state: `complete`, `first_screen_only`, `empty` (a real zero) or `not_measured`.
  **Not measured is never shown as 0.**
- **Duplicate store:** S07 "Indiranagar 100ft Rd" returns exactly S03 "Indiranagar"'s shelf in 100% of 168 searches, at the same coordinates.
  It's one store listed twice, so it's excluded. Otherwise every average counts Indiranagar double.
- **Partial outage:** on 9 Nov only the first screen was measured at S01, S02, S04, S05 and S06. Every visibility number uses positions
  1–8 only, so those numbers are complete. Positions 9–24 are reported as unknown, not empty.
- **Not sold:** matcha powder returns nothing in Pune on every day. That's "not applicable", not 0% visibility.

**Metrics** (`qs/metrics.py`, shared by the page and the ask-box, so they can't disagree)
- **First screen only** (positions 1–8). Position 20 is worth about nothing.
- **Organic and sponsored shares are always separate.** A blended number would have hidden the main story: Brawn bought 100%
  of the ad slots while Peakfuel's earned share fell at the same time.
- **Weighting:** across keywords, by monthly searches. Within a keyword, each store counts equally, because we have no per-store
  traffic. This is stated on the page.
- **Noise thresholds.** The two ad slots rotate between brands, so sponsored share swings ~10 pts a week with nobody doing
  anything. The "lost ground" list only shows moves beyond 5 pts organic or 15 pts sponsored.
- **Stock.** A product is out at a store on a day if every listing of it we saw there said so. If it didn't appear, its stock is
  unknown, not "in stock". About 1 in 12 listings shows out of stock on any given day at random, so an alert needs 3+
  consecutive days (with 2 days we got false alarms).
- **Change point.** The headline finds the day a share dropped and stayed down, and compares before and after that day. It
  doesn't just compare calendar weeks, which would dilute the 11 Nov change.
- **The headline is generated by code, not by the LLM**, so the first thing the brand manager reads can't be hallucinated.

**Ask-box**
- The model can't see the database directly. It calls **9 tools** that wrap `qs/metrics.py` (visibility, compare periods, brand shares, explain a
  change, top movers, stock, data quality, overview) plus a **read-only SQL** fallback (single SELECT, read-only connection,
  query budget) for the long tail. Each tool result carries coverage, so the model can say what wasn't measured.
- **The tools don't trust the model's arguments either.** Testing with real small models showed two silent failure modes:
  they get date arithmetic wrong ("this week" sent as 8 or 14 days), and a misspelled argument (`keyword` for `keywords`)
  was ignored, so the answer covered every keyword while claiming to be about one. Now "yesterday / last 7 days / previous
  7 days" are resolved in code (`period=`), unknown arguments and overlapping periods are rejected with an error the model
  can correct, and "not sold here" comes back as text in the share fields, not as a missing number.
- **How we know its answers are right:**
  1. *Live, on every answer:* every number in the reply is checked against the numbers the tools returned. The page shows
     "✓ N numbers traced to the data", or a warning naming any number it can't trace. "Show working" lists every tool call and result.
  2. *Pipeline proof:* `verify_crawl.py` checks all 39,496 stored listings against the mock's generator (0 mismatches).
     `verify_metrics.py` recomputes 1,225 share figures and the stock alerts with an independent implementation
     (`eval/ground_truth.py`) and gets the same numbers.
  3. *Ask-box evals:* `run_ask_evals.py` asks 16 questions, including traps: a category not sold in a city, revenue we
     don't have, a date outside the data, the duplicate store, the outage day. It grades the replies against ground-truth
     numbers and required facts. Transcripts go to `eval/results/`.

## Ask-box results

16 questions, final code, 27 Nov 2026, Windows 11. The local models ran on an RTX 5070 (12 GB) through Ollama with a
16k context. Latency includes free-tier rate-limit waits for the hosted models.

| Model | Where it runs | Passed | Avg latency | Untraced numbers | Notes |
|---|---|---|---|---|---|
| openai/gpt-oss-120b | Groq free tier (default for `QS_LLM=groq`) | **16/16** | 21.8 s | 0 | one run · [transcript](eval/results/ask_eval_groq_openai_gpt-oss-120b.md) |
| qwen3:8b | **local**, Ollama, no key | **15/16** | 25.6 s | 0 | miss: answered "20 Nov is outside the data" correctly but without calling a tool · [transcript](eval/results/ask_eval_ollama_qwen3_8b.md) |
| openai/gpt-oss-20b | Groq free tier | 15/16 | 41.4 s | 1 | miss: added organic + sponsored into one figure; the checker flagged it · [transcript](eval/results/ask_eval_groq_openai_gpt-oss-20b.md) |
| qwen2.5:14b | local, Ollama | 11/16 | 10.3 s | 2 | was 7/16 before the tool fixes; misses are date and period mix-ups and one "0%" for a category not sold · [transcript](eval/results/ask_eval_ollama_qwen2.5_14b.md) |
| gemini-2.5-flash | Gemini free tier | 4/4 of a subset (Q1, 4, 5, 7) | 19.8 s | 0 | free tier is 20 requests/day; a full run needs ~40 · [transcript](eval/results/ask_eval_gemini_gemini-2.5-flash_only_1_4_5_7.md) |

**What small local models get wrong, and what fixed it.** Most failures were not reasoning errors but the model and the
tools misunderstanding each other: an 8B model computes dates badly ("this week" became 8 or 14 days), sends a brand as a
keyword, subtracts two returned numbers to get a third (an untraced 22.5%), or tells the user to call a tool instead of
calling it. Each was fixed where it starts: the tools now resolve periods themselves, return before/after/change
explicitly, reject wrong or out-of-range arguments with a message the model can act on, and `compare_periods` includes the
"why", so one call answers "how did we do". That took qwen3:8b from 7/16 to 15/16 without making the bigger models worse.
What remains is prose the number check can't see (an invented reason, a mislabelled date), which is why the eval also
grades required facts.

## Platform misbehaviour found, and what happens to it

| Seen | How we noticed | What we do |
|---|---|---|
| 429 + Retry-After | status code | pause all workers for Retry-After; stay under the limit in the first place |
| random 500s (~3%) | status code | retry with backoff |
| 200 OK but empty, no `total` (~4%) | response validation | treated as a failure and retried, never stored as an empty search |
| 502 on pages 2–3, 9 Nov, 5 stores | persistent after retries | circuit breaker; stored as failed; first screen still complete; deep positions shown as unknown |
| Baner sometimes hangs 8s | timeouts | 4s timeout + retry |
| S07 duplicates S03 | identical shelves + coordinates | excluded from all numbers, explained on the page; the ask-box redirects questions about it |
| response for a different store | `store_id` echo check | rejected and re-fetched (built in; didn't happen in our runs) |
| matcha powder never sold in Pune | empty on every day | "not applicable", not 0% |

## What I left out
- **Scheduling, alerting and multi-run history.** One crawl covers the 14 days. There's no cron job or "crawl run" dimension yet (see scaling).
- **Units in stock and prices in the metrics.** The API gives no units. Price and discount are stored but not analysed. A
  competitor price-cut view would be next.
- **Auth on the page**, and multiple brands. The brand is one setting (`QS_BRAND`).
- **A charting library or front-end framework.** The page is one HTML file with hand-written SVG charts (hover tooltips, light/dark).

## Running this every night for 40 stores × 150 keywords × 4 times a day
That's 24,000 searches per day, ~72,000 page requests, ~18,000 per crawl window.
- **Crawl less, smarter.** Visibility needs page 1 only. Fetch pages 2–3 once a day, or only when stock tracking needs them. That's roughly 3× fewer requests.
- **A queue, not a thread pool.** Shard work as (store, keyword, slot) jobs in a queue (Postgres `SKIP LOCKED`, SQS or Redis).
  Run several workers, each with its own rate budget per account or IP. Idempotent upserts keyed on (run_slot, store, keyword, page).
- **Time of day becomes a dimension.** Add `crawl_slot` (e.g. 08:00, 12:00, 17:00, 21:00) and `crawled_at` to every row. The page shows yesterday's
  slots plus intraday changes.
- **Postgres**, partitioned by day. Raw responses gzipped to object storage, with the row keeping a pointer. Metrics precomputed
  into daily aggregate tables after each crawl (store × keyword × brand × slot). The page and ask-box read aggregates, not
  raw rows. Retention on raw data.
- **Monitoring and alerts on the data, not just the process:** coverage below 98% for a slot, a new duplicate or moved store, the share of silent
  failures, a schema change in responses, a sudden jump in 429s. Data that wasn't measured goes onto the page as a banner, as it does now.
- **Real-platform concerns:** session refresh, location set per store, bot checks and backoff on them, a store-ID map
  maintained from coordinates.
- **Ask-box:** the same tools over aggregates, with response caching for common questions and the eval set run in CI on every change.

## Where I disagreed with the AI's code
Almost all of the code was AI-written. These are the places where its first version was wrong, and the review, the tests or a
real run caught it. The chat logs show each one. NOTES.md has the details of the Windows run.

**Wrong conclusions in the analysis**
- The first cause attribution named a single competitor ("Nutrova took organic slots"). In fact the slots went to several
  brands. It now reports our drop store by store and lists every brand that gained.
- Stock alerts at 2 consecutive days produced false alarms from random out-of-stock blips. Raised to 3.
- The "lost ground" list first ranked pure noise (sponsored share moving ±5–7 pts from ad rotation). Added noise thresholds.
- The headline mixed calendar-week numbers with "since 11 Nov" numbers in one sentence. Unified it on the detected change point.

**Crawler and verification**
- The crawler stalled on the 9 Nov outage, with all workers retrying dead pages. Added a per-store-day circuit breaker, then
  narrowed it to deep pages only, after it caused a page-1 miss.
- Success was logged before the page was committed, so a kill between the two looked like a duplicate fetch. Moved it into
  the same transaction.
- verify_metrics first failed by 0.1–1 pt. One search was (correctly) not measured, but ground truth still counted it.
  Made the comparison like-for-like and added the crawler's sweep pass.

**Found only by running it on Windows and against real models**
- `strftime("%-d")` is Linux-only, so the morning page crashed on Windows. The cloud tests had passed because they ran on Linux.
- Tool arguments were trusted. A model sent `keyword` instead of `keywords`, the tool silently answered for all keywords,
  and the number checker passed it because the number really was in a tool result. Unknown arguments are now rejected.
- Small models couldn't do date arithmetic ("this week" became 8 or 14 days). Periods are now resolved in code (`period=`).
- "Not applicable" came back as `null` plus a note, and models still said "0%". The fields now carry the words, not a null.
- A fresh-clone test that crawled only 2 days crashed the morning page: an empty "previous week" was treated as
  "all days". Now short history shows "not enough history yet", and comparison tools say how many days exist.
- The number checker crashed on en dashes ("11–14 Nov"), and Groq blocked Python's default User-Agent.
- I did **not** relax the grader where a model was genuinely wrong: answering without a tool call, or "0%" for a category
  that isn't sold. Both are the errors the brief is about.

## AI chat logs
See `ai_logs/`.
