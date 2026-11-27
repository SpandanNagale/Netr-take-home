"""SQLite storage. One file, WAL mode, every page written in its own transaction.

Tables
  stores, keywords      reference data from the platform
  pages                 one row per (store, keyword, day, page) we tried: status ok|failed, the raw body, why it failed
  results               normalised listings, written in the SAME transaction as the page row that produced them
  fetch_log             every HTTP attempt (for debugging and the README numbers)
"""
import os
import sqlite3

DEFAULT_DB = os.environ.get("QS_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "quickshelf.db"))

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS stores(
  store_id TEXT PRIMARY KEY, name TEXT, city TEXT, lat REAL, lng REAL);
CREATE TABLE IF NOT EXISTS keywords(
  keyword TEXT PRIMARY KEY, monthly_searches INTEGER);
CREATE TABLE IF NOT EXISTS pages(
  store_id TEXT, keyword TEXT, day TEXT, page INTEGER,
  status TEXT NOT NULL,              -- ok | failed
  http_status INTEGER, total INTEGER, n_results INTEGER,
  attempts INTEGER, error TEXT, fetched_at TEXT, raw TEXT,
  PRIMARY KEY(store_id, keyword, day, page));
CREATE TABLE IF NOT EXISTS results(
  store_id TEXT, keyword TEXT, day TEXT, position INTEGER,
  product_id TEXT, title TEXT, brand TEXT, price INTEGER, mrp INTEGER,
  in_stock INTEGER, sponsored INTEGER, page INTEGER,
  PRIMARY KEY(store_id, keyword, day, position));
CREATE TABLE IF NOT EXISTS fetch_log(
  ts TEXT, store_id TEXT, keyword TEXT, day TEXT, page INTEGER,
  http_status INTEGER, outcome TEXT, latency_ms INTEGER);
CREATE INDEX IF NOT EXISTS ix_results_kd ON results(keyword, day);
CREATE INDEX IF NOT EXISTS ix_results_brand ON results(brand, day);
"""


def connect(path=None, readonly=False):
    path = path or DEFAULT_DB
    if readonly:
        con = sqlite3.connect("file:%s?mode=ro" % path, uri=True, check_same_thread=False)
    else:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        con = sqlite3.connect(path, timeout=30, check_same_thread=False)
        con.executescript(SCHEMA)
    con.row_factory = sqlite3.Row
    return con
