"""Kill-and-restart test: what Netr will do to the crawler, automated.

    python eval/test_resume.py            # needs the mock running on :8765

Crawls two days into a fresh DB, kill -9's the crawler at random moments several times, restarts it each time,
then checks that (a) nothing was fetched twice once stored, (b) no page is half-written, and
(c) every stored listing matches the mock's ground truth.
"""
import os
import random
import sqlite3
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAYS = ["2026-11-09", "2026-11-14"]   # includes the day with the outage


def main():
    db = os.path.join(tempfile.mkdtemp(), "resume_test.db")
    env = dict(os.environ, QS_DB=db, PYTHONPATH=ROOT)
    cmd = [sys.executable, "-m", "qs.crawler", "--db", db, "--days", *DAYS]
    for i in range(4):
        p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t = random.uniform(4, 12)
        time.sleep(t)
        p.kill()   # SIGKILL: no clean-up code runs
        p.wait()
        con = sqlite3.connect(db)
        n = con.execute("SELECT COUNT(*) FROM pages WHERE status='ok'").fetchone()[0]
        print("run %d: killed after %.1fs, %d pages stored so far" % (i + 1, t, n))
    print("final run, to completion...")
    subprocess.run(cmd, cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
    con = sqlite3.connect(db)
    half = con.execute("""SELECT COUNT(*) FROM pages p WHERE status='ok' AND n_results !=
        (SELECT COUNT(*) FROM results r WHERE r.store_id=p.store_id AND r.keyword=p.keyword AND r.day=p.day AND r.page=p.page)""").fetchone()[0]
    refetched = con.execute("""SELECT COUNT(*) FROM (SELECT store_id,keyword,day,page FROM fetch_log WHERE outcome='ok'
        GROUP BY 1,2,3,4 HAVING COUNT(*)>1)""").fetchone()[0]
    print("half-written pages: %d   pages fetched successfully more than once: %d" % (half, refetched))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "eval", "verify_crawl.py")], env=env, capture_output=True, text=True)
    print(r.stdout.strip())
    ok = half == 0 and refetched == 0 and r.returncode == 0
    print("RESUME TEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
