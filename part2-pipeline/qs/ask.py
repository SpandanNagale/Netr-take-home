"""Ask-box: plain-English questions answered from the crawl via tool calls.

Pick a model with environment variables. QS_LLM chooses the provider (or the first key found is used):
  QS_LLM=ollama       local, no key       OLLAMA_BASE_URL (default http://localhost:11434), QS_MODEL (default qwen3:8b)
  QS_LLM=gemini       GEMINI_API_KEY      QS_MODEL (default gemini-2.5-flash)
  QS_LLM=groq         GROQ_API_KEY        QS_MODEL (default openai/gpt-oss-120b)
  QS_LLM=openrouter   OPENROUTER_API_KEY  QS_MODEL (no default: free model ids change, pick one with tool support)
  QS_LLM=anthropic    ANTHROPIC_API_KEY   QS_MODEL / ANTHROPIC_MODEL (default claude-sonnet-5-5)
  QS_LLM=openai       OPENAI_API_KEY      QS_MODEL / OPENAI_MODEL (default gpt-4.1-mini), OPENAI_BASE_URL for any
                                          other OpenAI-compatible server (Z.AI, Cohere compatibility API, vLLM...)
All except anthropic use the OpenAI-compatible chat-completions API with tool calling. Free tiers rate-limit hard,
so 429s are retried with backoff.

How we keep answers honest:
  1. The model never sees raw data dumps. It calls tools that run the same metric code as the page.
  2. The system prompt forbids numbers that aren't in a tool result, and requires "not measured" over guesses.
  3. After the answer is written, verify_numbers() checks every number in it against the tool results.
     Anything that can't be traced is flagged in the UI next to the answer.
  4. eval/run_ask_evals.py asks a fixed set of questions whose answers are computed independently from the
     mock's ground truth, and grades the replies.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date

from . import metrics as M
from . import tools as T

MAX_TURNS = 8

SYSTEM = """You answer a brand manager's questions about {brand}'s visibility on QuickShelf, a quick-commerce app, using only
the tools provided. Data covers {first} to {last} ("yesterday" = {last}; "this week" or "last 7 days" = the 7 days ending {last};
"last week" = the 7 days before that). Cities: {cities}.

Rules:
- Always call at least one tool before answering, even to confirm that something is outside the data. For sales,
  revenue, orders or units, call data_quality first and answer from its what_is_never_measured list. Never tell the user
  to call a tool: call it yourself.
- For yesterday, this week (last 7 days) or last week, pass period="yesterday" / "last_7_days" / "previous_7_days"
  instead of computing dates. For one specific day ("last Tuesday"), pass start_day = end_day =
  that date. For "before and after <date>", use compare_periods: before = {first_day} to the day before, after = that date
  to {last_day}.
- Every number you state must come from a tool result in this conversation. Never estimate or compute new figures in your
  head beyond simple subtraction of two returned numbers. If you need a number, call a tool.
- Shares are first-screen (positions 1-8) and always split into organic (earned) and sponsored (paid). Never add them into a
  combined or total visibility figure.
- If something wasn't measured, or is outside the data (other dates, cities, keywords, sales, revenue, units), say so plainly.
  Never present a missing value as zero: for a keyword not sold in a city say "not applicable" (no share figure).
  If coverage_pct < 100, mention it.
- If a tool result has "notes" or "note" (e.g. a store was swapped for its duplicate, a change point), tell the user.
- For "how did we do" questions, give the share, the change vs the previous period (compare_periods), and if it moved,
  the main reason (explain_change), naming the competitor involved.
- For "why" questions use explain_change and stock: separate competitor ads, competitor organic gains, and our stock.
- Lead with the answer in one sentence, then at most 3 short supporting points. Use %, 1 decimal at most. No tables
  unless asked. Plain language for a busy brand manager."""


def system_prompt(D):
    wd = lambda d: "%s (%s)" % (d, date.fromisoformat(d).strftime("%A"))  # so "last Tuesday" can be worked out
    return SYSTEM.format(brand=M.BRAND, first=wd(D.days[0]), last=wd(D.latest), cities=", ".join(D.cities),
                         first_day=D.days[0], last_day=D.latest)


# ---- providers (raw HTTP, no SDK needed) ----------------------------------------------------------
def _post(url, headers, body, timeout=120):
    """POST JSON. Free tiers return 429 often: wait (Retry-After if given) and try again, up to 5 times."""
    for attempt in range(6):
        req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json",
                                                                       "user-agent": "quickshelf-askbox/1.0",  # Cloudflare (Groq) 403s urllib's default
                                                                       **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            err = e.read().decode(errors="replace")
            if "per day" in err.lower() or "perday" in err.lower():  # daily free-tier quota: waiting won't help
                raise RuntimeError("The model's daily free quota is used up (HTTP %s). Try tomorrow, another QS_MODEL, "
                                   "or another provider (QS_LLM=ollama runs locally)." % e.code)
            if e.code in (429, 503) and attempt < 5:
                wait = e.headers.get("Retry-After")
                time.sleep(min(60, float(wait)) if wait and wait.replace(".", "").isdigit() else 2 * 2 ** attempt)
                continue
            raise RuntimeError("LLM API error %s: %s" % (e.code, err[:500]))
        except (TimeoutError, urllib.error.URLError) as e:
            raise RuntimeError("Can't reach the model at %s (%s). Is it running / is the URL right?" % (url, e))


# name -> (base url, key env var, default model)
PRESETS = {
    "ollama": (lambda: os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/") + "/v1", None, "qwen3:8b"),
    "gemini": (lambda: "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", "gemini-2.5-flash"),
    "groq": (lambda: "https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b"),
    "openrouter": (lambda: "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", None),
    "openai": (lambda: os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"), "OPENAI_API_KEY", "gpt-4.1-mini"),
}
KEY_ORDER = [("anthropic", "ANTHROPIC_API_KEY"), ("gemini", "GEMINI_API_KEY"), ("groq", "GROQ_API_KEY"),
             ("openrouter", "OPENROUTER_API_KEY"), ("openai", "OPENAI_API_KEY")]


def provider():
    forced = os.environ.get("QS_LLM")
    if forced:
        return forced
    for name, env in KEY_ORDER:
        if os.environ.get(env):
            return name
    return None


def _anthropic_loop(D, question, history, trace):
    key = os.environ["ANTHROPIC_API_KEY"]
    base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    model = os.environ.get("QS_MODEL") or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    msgs = [{"role": m["role"], "content": m["content"]} for m in history] + [{"role": "user", "content": question}]
    tools = T.schemas()
    for _ in range(MAX_TURNS):
        r = _post(base + "/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"},
                  {"model": model, "max_tokens": 1200, "system": system_prompt(D), "tools": tools, "messages": msgs,
                   "temperature": 0})
        msgs.append({"role": "assistant", "content": r["content"]})
        calls = [c for c in r["content"] if c["type"] == "tool_use"]
        if not calls:
            return "".join(c.get("text", "") for c in r["content"] if c["type"] == "text").strip(), model
        results = []
        for c in calls:
            out = T.run(D, c["name"], c["input"])
            trace.append({"tool": c["name"], "args": c["input"], "result": out})
            results.append({"type": "tool_result", "tool_use_id": c["id"], "content": json.dumps(out, default=str)})
        msgs.append({"role": "user", "content": results})
    return "I couldn't finish that within %d tool calls. Try a narrower question." % MAX_TURNS, model


def _openai_loop(D, question, history, trace, name="openai"):
    base_fn, key_env, default_model = PRESETS[name]
    base = base_fn().rstrip("/")
    key = os.environ.get(key_env, "") if key_env else "ollama"
    model = os.environ.get("QS_MODEL") or (os.environ.get("OPENAI_MODEL") if name == "openai" else None) or default_model
    if not model:
        raise RuntimeError("Set QS_MODEL for %s (a model id that supports tool calling)." % name)
    if key_env and not key:
        raise RuntimeError("%s is not set." % key_env)
    msgs = [{"role": "system", "content": system_prompt(D)}] + \
           [{"role": m["role"], "content": m["content"]} for m in history] + [{"role": "user", "content": question}]
    tools = [{"type": "function", "function": {"name": s["name"], "description": s["description"],
                                               "parameters": s["input_schema"]}} for s in T.schemas()]
    for _ in range(MAX_TURNS):
        try:
            r = _post(base + "/chat/completions", {"authorization": "Bearer " + key},
                      {"model": model, "messages": msgs, "tools": tools, "temperature": 0})
        except RuntimeError as e:
            if "tool_use_failed" not in str(e):  # Groq rejects a malformed tool call (e.g. null for an optional field)
                raise
            msgs.append({"role": "user", "content": "Your last tool call was rejected: %s. Omit optional arguments "
                                                    "instead of sending null, and try again." % str(e)[:300]})
            continue
        if not r.get("choices"):
            raise RuntimeError("Model returned no answer: %s" % json.dumps(r)[:300])
        m = r["choices"][0]["message"]
        msgs.append({k: v for k, v in m.items() if k in ("role", "content", "tool_calls")})
        if not m.get("tool_calls"):
            # reasoning models (qwen3, deepseek-r1) may put their thinking inside the content; the user only needs the answer
            return re.sub(r"(?s)<think>.*?</think>", "", m.get("content") or "").strip(), model
        for c in m["tool_calls"]:
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
            except ValueError:
                args = {}
            out = T.run(D, c["function"]["name"], args)
            trace.append({"tool": c["function"]["name"], "args": args, "result": out})
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(out, default=str)})
    return "I couldn't finish that within %d tool calls. Try a narrower question." % MAX_TURNS, model


# ---- answer verification ---------------------------------------------------------------------------
NUM_RE = re.compile(r"(?<![\w-])([+\-−]?\d[\d,]*(?:\.\d+)?)\s*(%|pts?|points?|percentage points)?")
MONTHS = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*"


def _numbers_in(obj, acc):
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        acc.add(float(obj))
    elif isinstance(obj, str):
        for m in re.finditer(r"[+-]?\d+(?:\.\d+)?", obj):
            acc.add(float(m.group()))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _numbers_in(k, acc)
            _numbers_in(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _numbers_in(v, acc)


def verify_numbers(answer, trace):
    """Return (checked, unverified) numbers in the answer. A number is verified if it matches any number in any
    tool result (or the difference of two of them, for 'down X pts') after rounding to what the answer shows."""
    known = set()
    for t in trace:
        _numbers_in(t["result"], known)
    known |= {abs(a - b) for a in list(known)[:400] for b in list(known)[:400]} if len(known) < 400 else set()
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", answer)                      # ISO dates
    rng = r"(\s*(?:[-–]|to|and)\s*\d{1,2}(?:st|nd|rd|th)?)?"  # "11–14 Nov", "Nov 1 to 14"
    text = re.sub(r"\b\d{1,2}(st|nd|rd|th)?" + rng + r"\s+" + MONTHS + r"(,?\s+20\d\d)?", " ", text, flags=re.I)  # 11 Nov 2026
    text = re.sub(MONTHS + r"\s+\d{1,2}\b" + rng + r"(,?\s+20\d\d)?", " ", text, flags=re.I)                  # Nov 11, 2026
    text = re.sub(r"\bS\d{2}\b|\bP\d{3}\b|positions?\s+\d+\s*[-–]\s*\d+", " ", text)  # ids, "positions 1-8"
    checked, bad = [], []
    for m in NUM_RE.finditer(text):
        raw = m.group(1).replace(",", "").replace("−", "-")
        v = abs(float(raw))
        if v < 10 and not m.group(2) and "." not in raw:  # small counts like "3 stores", "7 days"
            continue
        dec = len(raw.split(".")[1]) if "." in raw else 0
        tol = 0.5 * 10 ** -dec + 1e-9
        ok = any(abs(v - k) <= tol for k in known) or (m.group(2) == "%" and any(abs(v - k * 100) <= tol for k in known))
        (checked if ok else bad).append(m.group(0).strip())
    return checked, bad


def ask(question, history=None, D=None):
    D = D or M.Data()
    trace = []
    p = provider()
    if not p:
        return {"answer": "No model configured. Set QS_LLM=ollama (local) or a key like GEMINI_API_KEY / GROQ_API_KEY "
                          "(see README) and restart.", "trace": [], "verified": [], "unverified": [], "model": None}
    if p != "anthropic" and p not in PRESETS:
        return {"answer": "Unknown QS_LLM=%s. Use one of: anthropic, %s." % (p, ", ".join(PRESETS)),
                "trace": [], "verified": [], "unverified": [], "model": None}
    try:
        if p == "anthropic":
            answer, model = _anthropic_loop(D, question, history or [], trace)
        else:
            answer, model = _openai_loop(D, question, history or [], trace, p)
    except RuntimeError as e:
        return {"answer": str(e), "trace": trace, "verified": [], "unverified": [], "model": None}
    # some models (gpt-oss) write 2026‑11‑11, 35 % and don’t: plain characters read the same and keep checks simple
    answer = answer.translate({0x2011: "-", 0x2010: "-", 0x202F: " ", 0xA0: " ", 0x2019: "'"})
    ok, bad = verify_numbers(answer, trace)
    return {"answer": answer, "trace": trace, "verified": ok, "unverified": bad, "model": "%s:%s" % (p, model)}


if __name__ == "__main__":
    import sys
    r = ask(" ".join(sys.argv[1:]) or "How did we do on protein bar this week?")
    print(r["answer"])
    print("\n[%s] tools: %s" % (r["model"], ", ".join(t["tool"] for t in r["trace"])))
    print("numbers traced to data: %s | NOT traced: %s" % (r["verified"], r["unverified"]))
