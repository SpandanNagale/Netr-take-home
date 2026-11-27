"""A fake model endpoint (Anthropic /v1/messages and OpenAI-compatible /v1/chat/completions) for testing the ask-box plumbing without a key.

    python eval/fake_llm.py &          # serves http://127.0.0.1:8799
    ANTHROPIC_API_KEY=x ANTHROPIC_BASE_URL=http://127.0.0.1:8799 python -m qs.ask "anything"

Turn 1: calls the `visibility` tool for protein bar this week. Turn 2: writes an answer using the numbers it got back,
plus one made-up number, so the number checker has something to catch.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    hits = 0

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("/chat/completions"):
            return self.openai(body)
        last = body["messages"][-1]
        if isinstance(last["content"], str):
            out = {"content": [{"type": "tool_use", "id": "t1", "name": "visibility",
                                "input": {"keywords": ["protein bar"], "start_day": "2026-11-08"}}], "stop_reason": "tool_use"}
        else:
            r = json.loads(last["content"][0]["content"])
            out = {"content": [{"type": "text", "text": "This week Peakfuel held %.1f%% of organic first-screen slots on protein bar "
                                "and %.1f%% of sponsored slots, with %.0f%% coverage. Sales were up 12.5%%." % (
                                    r["organic_share_pct"], r["sponsored_share_pct"], r["coverage_pct"])}], "stop_reason": "end_turn"}
        b = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


    def openai(self, body):
        H.hits += 1
        if H.hits == 1:  # first call: pretend we're rate limited, to exercise the retry
            self.send_response(429)
            self.send_header("Retry-After", "1")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        last = body["messages"][-1]
        if last["role"] == "user":
            msg = {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {
                "name": "visibility", "arguments": json.dumps({"keywords": ["protein bar"], "start_day": "2026-11-08"})}}]}
        else:
            r = json.loads(last["content"])
            msg = {"role": "assistant", "content": "This week Peakfuel held %.1f%% of organic first-screen slots on protein bar." % r["organic_share_pct"]}
        b = json.dumps({"choices": [{"message": msg}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8799), H).serve_forever()
