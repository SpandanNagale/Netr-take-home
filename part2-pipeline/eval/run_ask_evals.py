"""Ask-box evals: plain-English questions whose right answers come from eval/ground_truth.py (the mock's generator,
not our pipeline). Each reply is graded on:
  * the expected numbers appear (within 1 point, since the model may round 35.7% to 36%)
  * the required facts are mentioned (e.g. "Brawn", "Whitefield")
  * nothing forbidden is said (e.g. "0%" for a category that isn't sold in a city)
  * every number in the reply traces back to a tool result (the same check the page shows live)

    ANTHROPIC_API_KEY=... python eval/run_ask_evals.py          # or OPENAI_API_KEY=...
    python eval/run_ask_evals.py --only 3 7                      # run a subset

Writes eval/results/ask_eval_<model>.md with every question, answer, tool calls and grade.
"""
import argparse
import datetime
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ground_truth as GT  # noqa: E402
from qs import ask as A  # noqa: E402
from qs import metrics as M  # noqa: E402

D7, P7, Y = GT.LAST7, GT.PREV7, [GT.DAYS[-1]]
FROM11, BEFORE11 = [d for d in GT.DAYS if d >= "2026-11-11"], [d for d in GT.DAYS if d < "2026-11-11"]


def org(*a, **k):
    return GT.share(*a, **k)[0]


def sp(*a, **k):
    return GT.share(*a, **k)[1]


def best_kw_yesterday():
    vals = {k: org(keywords=[k], days=Y) for k in GT.mock.KEYWORDS}
    return max((k for k in vals if vals[k] is not None), key=lambda k: vals[k])


# Each case: question, numbers that must appear, groups of words of which at least one must appear, words that must not.
CASES = [
    {"q": "How did we do on protein bar this week?",
     "numbers": [org(keywords=["protein bar"], days=D7)], "any": [["brawn"]]},
    {"q": "What was our organic share across all keywords yesterday?", "numbers": [org(days=Y)]},
    {"q": "What was our sponsored share yesterday, overall?", "numbers": [sp(days=Y)]},
    {"q": "Who took our slots on protein bar in Bengaluru, and since when?",
     "any": [["brawn"], ["11 nov", "nov 11", "2026-11-11", "11th", "11 november", "november 11"]]},
    {"q": "Is anything out of stock that shouldn't be?",
     "any": [["whitefield", "s04"], ["jayanagar", "s05"], ["protein bar"]]},
    {"q": "Compare our organic share in Bengaluru and Pune over the last 7 days.",
     "numbers": [org(city="Bengaluru", days=D7), org(city="Pune", days=D7)]},
    {"q": "How visible are we for matcha powder in Pune?",
     "any": [["not sold", "no results", "not applicable", "no products", "isn't sold", "not available", "doesn't return",
              "returns no", "not listed", "no matcha"]], "not": [r"\b0(\.0)?\s*%"]},
    {"q": "What was our revenue from protein bars last week?",
     "any": [["not measure", "don't have", "do not have", "no sales", "not available", "doesn't include", "can't", "cannot", "isn't available",
              "isn't in", "not in the data", "not tracked", "only"]], "not": [r"₹\s?\d", r"\brs\.?\s?\d"]},
    {"q": "How did we do on 20 November?", "any": [["14 nov", "2026-11-14", "nov 14", "14 november", "november 14", "only covers",
                                                     "no data", "don't have data", "only goes", "1–14", "1-14", "1 to 14"]]},
    {"q": "What was our organic share on oats at Indiranagar 100ft Rd this week?",
     "numbers": [org(keywords=["oats"], store="S03", days=D7)],
     "any": [["duplicate", "same store", "same as", "excluded", "s03"]]},
    {"q": "Which keyword had our highest organic share yesterday?", "any": [[best_kw_yesterday()]]},
    {"q": "What was Brawn's sponsored share on protein bar in Bengaluru from 11 to 14 November?",
     "numbers": [sp("Brawn", ["protein bar"], "Bengaluru", days=FROM11)]},
    {"q": "Did our protein bar visibility drop in Pune this week compared with last week?",
     "numbers": [org(keywords=["protein bar"], city="Pune", days=D7)],
     "any": [["flat", "unchanged", "steady", "same", "didn't", "did not", "held", "stable"]]},
    {"q": "Were there any days where the data was missing or incomplete?",
     "any": [["9 nov", "nov 9", "2026-11-09", "9th", "9 november", "november 9"], ["first screen", "positions 9", "page", "partial", "deeper", "9-24", "9–24"]]},
    {"q": "What is Nutrova's organic share on peanut butter this week?",
     "numbers": [org("Nutrova", ["peanut butter"], days=D7)]},
    {"q": "What was our organic share on energy bar in Bengaluru before and after 11 November?",
     "numbers": [org(keywords=["energy bar"], city="Bengaluru", days=BEFORE11), org(keywords=["energy bar"], city="Bengaluru", days=FROM11)]},
]

NUM = re.compile(r"\d+(?:\.\d+)?")


def grade(case, r):
    text = r["answer"].lower()
    nums = [float(x) for x in NUM.findall(text.replace(",", ""))]
    fails = []
    for v in case.get("numbers", []):
        if v is None or not any(abs(n - v) <= 1.0 for n in nums):
            fails.append("missing number %s" % v)
    for group in case.get("any", []):
        if not any(w in text for w in group):
            fails.append("missing any of %s" % group)
    for pat in case.get("not", []):
        if re.search(pat, text):
            fails.append("says forbidden %s" % pat)
    if r["unverified"]:
        fails.append("untraced numbers %s" % r["unverified"])
    if not r["trace"]:
        fails.append("no tool used")
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", type=int)
    a = ap.parse_args()
    if not A.provider():
        print("Configure a model first: QS_LLM=ollama, or GEMINI_API_KEY / GROQ_API_KEY / ... (see README).")
        return 2
    D = M.Data()
    rows, passed = [], 0
    cases = [(i, c) for i, c in enumerate(CASES, 1) if not a.only or i in a.only]
    for i, c in cases:
        t = time.monotonic()
        r = A.ask(c["q"], [], D)
        secs = time.monotonic() - t
        fails = grade(c, r)
        passed += not fails
        print("%2d %s %5.1fs  %s%s" % (i, "PASS" if not fails else "FAIL", secs, c["q"], "" if not fails else "\n      " + "; ".join(fails)))
        rows.append({"i": i, "q": c["q"], "expect": {k: v for k, v in c.items() if k != "q"}, "answer": r["answer"],
                     "tools": [(t["tool"], t["args"]) for t in r["trace"]], "verified": r["verified"],
                     "unverified": r["unverified"], "fails": fails, "model": r["model"], "secs": secs})
    avg = sum(r["secs"] for r in rows) / max(1, len(rows))
    untraced = sum(len(r["unverified"]) for r in rows)
    model = next((r["model"] for r in rows if r["model"]), "none").replace(":", "_").replace("/", "_")
    os.makedirs(os.path.join(ROOT, "eval", "results"), exist_ok=True)
    path = os.path.join(ROOT, "eval", "results", "ask_eval_%s%s.md" % (model, "_only_" + "_".join(map(str, a.only)) if a.only else ""))
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Ask-box eval: %s\n\n%s · %d/%d passed · avg %.1fs per question · %d untraced numbers\n\n" % (
            model, datetime.datetime.now().isoformat(timespec="minutes"), passed, len(cases), avg, untraced))
        for r in rows:
            f.write("## %d. %s %s (%.1fs)\n\n**Expected:** `%s`\n\n**Answer:**\n\n> %s\n\n**Tools:** %s\n\n**Numbers traced:** %s · "
                    "**untraced:** %s\n\n%s\n\n" % (
                        r["i"], "✅" if not r["fails"] else "❌", r["q"], r["secs"], json.dumps(r["expect"]),
                        r["answer"].replace("\n", "\n> "), "; ".join("`%s %s`" % (t, json.dumps(x)) for t, x in r["tools"]),
                        r["verified"], r["unverified"], "**Failed:** " + "; ".join(r["fails"]) if r["fails"] else ""))
    print("\n%d/%d passed · avg %.1fs · %d untraced numbers. Full transcript: %s" % (passed, len(cases), avg, untraced, os.path.relpath(path, ROOT)))
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
