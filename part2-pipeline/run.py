#!/usr/bin/env python3
"""One entry point.  Python 3.10+, standard library only.

  python run.py crawl      crawl QuickShelf into data/quickshelf.db (resumes if stopped)
  python run.py checks     decide what can be trusted; print the data-quality report
  python run.py serve      morning page + ask-box on http://127.0.0.1:8000
  python run.py all        crawl -> checks -> serve
  python run.py verify     prove the pipeline against the mock's ground truth (crawl, metrics)
  python run.py evals      run the ask-box eval questions (needs a model key)

Options after the command are passed through, e.g.  python run.py crawl --base http://127.0.0.1:9000
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path=os.path.join(ROOT, ".env")):
    """KEY=value lines from .env (optional, git-ignored). Real environment variables win. Never printed."""
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.split(" #")[0].strip().strip("\"'"))


def py(*args):
    r = subprocess.run([sys.executable, *args], cwd=ROOT)
    if r.returncode:
        sys.exit(r.returncode)


def main():
    load_dotenv()
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")  # Windows consoles default to cp1252; answers may contain ₹, →
    cmd, rest = (sys.argv[1] if len(sys.argv) > 1 else "help"), sys.argv[2:]
    if cmd == "crawl":
        py("-m", "qs.crawler", *rest)
    elif cmd == "checks":
        py("-m", "qs.checks")
    elif cmd == "serve":
        py("-m", "qs.server", *rest)
    elif cmd == "all":
        py("-m", "qs.crawler", *rest)
        py("-m", "qs.checks")
        py("-m", "qs.server")
    elif cmd == "verify":
        py("eval/verify_crawl.py")
        py("eval/verify_metrics.py")
    elif cmd == "evals":
        py("eval/run_ask_evals.py", *rest)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
