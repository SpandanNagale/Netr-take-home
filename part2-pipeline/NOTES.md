# NOTES: judgment calls during the Windows run-through (26 Nov 2026)

Details behind the README's "Where I disagreed with the AI's code".

## Bugs found by running on Windows / against real models

- **`strftime("%-d %b")` crashes on Windows** (glibc-only flag). It sits in `metrics.headline()`, so on Windows the morning
  page and the ask-box `overview` tool both failed. The cloud verification passed because it ran on Linux and
  `verify_metrics` never calls `headline()`. Fixed with `"{0.day} {0:%b}".format(...)`.
- **Number checker crashed on en dashes.** `[+-−]` in `NUM_RE` is a character *range* from `+` to `−` (U+2212) and
  includes `–`, so "11–14 Nov" became `float("–14")`. Escaped the hyphen.
- **Groq returned 403 (Cloudflare 1010) for every request.** It blocks urllib's default User-Agent. `_post` now sends its own.
- **Ollama's default context is 4,096 tokens**, and the tool definitions alone are ~2,400. qwen3:8b then "described" tool
  calls in prose instead of making them, or timed out. The OpenAI-compatible endpoint ignores `options.num_ctx`, so the fix
  is a README line (`OLLAMA_CONTEXT_LENGTH=16384 ollama serve`), not code.
- **Tool arguments were trusted.** A model sent `keyword` instead of `keywords`. The tool ignored the unknown key and
  answered for *all* keywords, and the reply said "protein bar". That's a confident wrong number that the number checker
  passes, because the number really is in a tool result. `tools.run()` now rejects unknown arguments with the list of valid ones.
- **Small models can't do date arithmetic.** "This week" came through as 8 or 14 days; "last 7 days" was mapped to "last
  week"; "previous week" for explain_change was invented in October. Added `period=` (yesterday / last_7_days /
  previous_7_days / all) resolved in code. I first named the values `this_week` / `last_week`, and every model mapped "last 7 days" to
  `last_week`, so I renamed them. Overlapping before/after periods are now rejected (one shared `_two_periods()` helper
  replaced three copies of the same block).
- **Not-applicable came back as `null` + a note**, and models still said "0%". The share and coverage fields now carry
  the text "not applicable (not sold here)". The note used to say "This is not 0% visibility", and models echoed the
  "0%", so the wording changed too.
- A list passed as `city` raised `AttributeError`, which `run()` didn't catch, so one bad tool call killed the whole eval.
  Now it's a tool error the model can correct.
- gpt-oss writes `2026‑11‑11` with non-breaking hyphens, `35 %` with narrow no-break spaces and `don’t` with curly
  apostrophes. These are normalised in the answer before checking, so correct answers stopped failing.

## Changes to setup / defaults

- `.env` was not git-ignored. Added. Keys are in `.env`, but the code only read real env vars, so `run.py` loads `.env`
  (8 lines, stdlib, real env vars win, inline `# comments` stripped, never printed).
- Groq's default `llama-3.3-70b-versatile` no longer exists (checked `/models`). Default is now `openai/gpt-oss-120b`.
  `gemini-2.5-flash` still exists.
- Anthropic default moved from `claude-sonnet-4-5` to `claude-sonnet-5-5` (current Sonnet). Not verified against
  Anthropic's `/models` because there's no key here. Check before submitting.
- `PYTHONIOENCODING=utf-8` for `run.py` children: a cp1252 console can't print `→` / `₹`.
- Daily-quota 429s (Gemini free tier is **20 requests/day per model**) now fail fast with a clear message instead of
  retrying for a minute per question.
- Resumed crawls print `resuming: N of M searches already done`.
- Eval runner records latency and untraced counts; a `--only` run writes its own file.

## Grader / eval changes (each one is arguable; here's why)

- **Q10 wording "last week" → "this week".** The expected number (9.5%) is from ground truth for the *last 7 days*, but
  the system prompt defines "last week" as the 7 days before that. A model that followed the prompt (19.0%) was marked
  wrong. The expected number is unchanged; the question now asks what the number answers.
- **Q9 accepts "1–14" / "1 to 14"** as stating the data range ("data covers November 1–14"): a correct answer was failing.
- Did *not* relax: the "no tool used" rule (an out-of-scope answer should still be grounded in `data_quality`), or the
  "0%" ban for matcha in Pune (a model saying "0% visibility" for a category that isn't sold is exactly the error the brief warns about).

## Things I changed my mind about

- I first assumed the restart slowness in `test_resume.py` (26 → 32 → 32 pages over three restarts) was Windows. It's the
  circuit breaker: its state is in memory, so each restart on 9 Nov (the outage day) re-learns that the deep pages are dead
  (5 retries with backoff, ~7s) before throughput recovers. Correctness is unaffected (0 half-written, 0 refetched). Left as is.
  Persisting the breaker would contradict "a failure yesterday may succeed today".
- I added a prompt rule "for one specific day pass start_day = end_day", and it made gpt-oss read "before 11 Nov" as the
  single day 10 Nov (it looped 8 times). Rewrote it to spell out the before/after case.

## Known limits (not fixed)

- 8B models still get wording wrong while every number traces. For example, qwen3:8b pinned *our* Whitefield stock-out on
  Brawn when asked about Brawn in Pune, and invented "Pune's stores are newer". The number check can't see this.
- Groq validates tool-call arguments server-side and returns 400 when gpt-oss sends `null` for an optional field. That's a
  Groq quirk; it shows up as an error answer for that question.

- The page needs at least 8 days crawled: with fewer, `build_dashboard` has no "previous week" and raises IndexError.
  Found by serving a 2-day test crawl. A reviewer who kills the crawler early and runs `serve` before restarting it would
  hit this. Fix if wanted: show "not enough days yet" instead of the weekly comparison.

## Day 2 (27 Nov): lifting qwen3:8b from 13/16 to 15/16

- **Q4 untraced "22.5%"** was model arithmetic: explain_change returned Brawn's sponsored share *after* (64.3) and the
  *change* (+41.8), and the model subtracted to get "before". Now `metrics.explain` also returns the before-shares (new
  fields only, no definition changed), and every brand change is before / after / change.
- **Q1 (no "Brawn")**: compare_periods told the model to call explain_change, and qwen repeated that hint to the user
  instead. For a single keyword, compare_periods now includes the causes and the top 3 competitor changes itself.
  Judgment call: the tool does a bit more work so that a 1-call model still answers "how did we do" fully.
- **Q8 (revenue, no tool)**: qwen told the *user* to call data_quality. The data_quality description now says "call this
  FIRST for sales, revenue, orders, units", and the prompt says "never tell the user to call a tool". "No tool used" is
  still a failure, on purpose.
- **Brand passed as keyword** ("Peakfuel" in keywords): the error now says it's a brand and how to pass it. qwen gave up on
  the old "unknown keyword" error.
- **Dates partly outside the data are now rejected.** Before, 31 Oct–6 Nov was silently clipped to 1–6 Nov, a 6-day
  "week" compared with a 7-day one.
- **compare_periods echoes its scope** (keywords, stores), like visibility does. qwen had dropped the keyword and reported
  an all-keyword share as "protein bar".
- **data_quality lists not-applicable keyword/city pairs.** qwen answered the matcha question from data_quality alone, didn't
  find it there, and invented "coverage 0%".
- **Groq `tool_use_failed` (400)** when gpt-oss sends `null` for an optional field: the loop now sends the error back to the
  model as a message and lets it retry, instead of showing the user a raw API error. Fixed Q13 on gpt-oss-120b.
- **Grader: Q8 also accepts "isn't available".** gpt-oss-120b said "Revenue … isn't available—our data never captures
  sales", grounded in data_quality. That's correct, and the list already had "not available". Expected numbers unchanged.
- gpt-oss-20b's Q15/Q16 failures yesterday were the daily quota (both pass on re-run). Its full run on the final code is
  15/16, so I dropped the partial `_only_15_16` file rather than merge.

## Mistakes / things to own

- While checking provider model ids, a urllib traceback printed part of the Gemini key into the assistant's terminal
  output (not into any repo file). **Rotate `GEMINI_API_KEY`.**
- A Groq run that ran out of daily quota overwrote the earlier 14/16 gpt-oss-120b transcript. Re-run
  `QS_LLM=groq python run.py evals` once the quota resets.
