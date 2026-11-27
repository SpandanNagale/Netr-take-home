"""Zepto search crawl.

python run.py            crawl everything not yet done (resumes), stability re-fetch, build CSV + checks
python run.py --check    checks only (no network)
python run.py --reparse  rebuild crawl.db rows from raw/ after a parser change, then checks (no network)
"""
import sys

from zepto.checks import run_checks
from zepto.crawl import crawl, reparse, stability, write_samples

SAMPLES = [  # one page 0 per locality, a later page, and pages with brand ads
    ("koramangala", "protein bar", 0),
    ("whitefield", "peanut butter", 0),
    ("yelahanka", "paneer", 0),
    ("koramangala", "protein bar", 1),
    ("whitefield", "energy drink", 0),
    ("yelahanka", "ice cream", 2),
]


def main():
    if "--reparse" in sys.argv:
        reparse()
    elif "--check" not in sys.argv:
        if not crawl() or not stability():
            sys.exit(2)  # session expired: fix session.curl and re-run, it resumes
        write_samples(SAMPLES)
    sys.exit(0 if run_checks() else 1)


if __name__ == "__main__":
    main()
