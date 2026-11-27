"""Load our logged-in session from a DevTools "Copy as cURL (bash)" file.

We keep every header and the cookie string, minus the ones we set ourselves per request.
Nothing here is ever printed or logged: values are secrets.
"""
import shlex
from pathlib import Path

SESSION_FILE = Path(__file__).resolve().parent.parent / "capture" / "session.curl"

# Headers we never copy from the capture:
# - request-signature: not enforced by the server (verified by hand), so we don't send it
# - content-length: requests computes it
# - request_id/requestid: fresh uuid4 per request
# - cookie: sent via the cookie jar instead
DROP = {"request-signature", "content-length", "request_id", "requestid", "cookie"}


def _dropped(name: str) -> bool:
    n = name.lower()
    return n in DROP or n.startswith("store_") or n == "storeid"  # store headers are set per locality


def load_session(path: Path = SESSION_FILE) -> tuple[dict, dict]:
    """Return (headers, cookies) parsed from the curl file."""
    tokens = shlex.split(path.read_text(encoding="utf-8").replace("\\\n", " "))
    headers, cookie_str = {}, ""
    for flag, value in zip(tokens, tokens[1:]):
        if flag in ("-H", "--header"):
            name, _, val = value.partition(":")
            if name.strip().lower() == "cookie":
                cookie_str = val.strip()
            elif not _dropped(name.strip()):
                headers[name.strip()] = val.strip()
        elif flag in ("-b", "--cookie"):
            cookie_str = value
    cookies = {}
    for part in cookie_str.split(";"):
        name, eq, val = part.strip().partition("=")
        if eq:
            cookies[name] = val
    return headers, cookies
