"""Loop locality x keyword x page, with a SQLite checkpoint so a re-run resumes."""
import gzip
import json
import sqlite3
from pathlib import Path

from .client import BadResponse, Client, SessionExpired
from .parse import COLUMNS, EXTRA, brand_ads, product_rows

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "crawl.db"
RAW_DIR = ROOT / "raw"
PAGES = 3  # 30 products per page -> top 90

ROW_COLS = COLUMNS + EXTRA
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS pages (
    locality TEXT, keyword TEXT, page INTEGER,
    status TEXT, http_status INTEGER, error TEXT, fetched_at TEXT,
    total_products INTEGER, has_reached_end INTEGER, last_position INTEGER,
    PRIMARY KEY (locality, keyword, page));
CREATE TABLE IF NOT EXISTS rows ({", ".join(f'"{c}"' for c in ROW_COLS)},
    PRIMARY KEY (locality, keyword, position));
CREATE TABLE IF NOT EXISTS brand_ads (locality, keyword, page, widget, brand, products);
CREATE TABLE IF NOT EXISTS stability (locality, keyword, position, first_product_id, first_sponsored,
    refetch_product_id, first_at, refetch_at);
"""


def load_config():
    stores = json.loads((ROOT / "stores.json").read_text(encoding="utf-8"))["localities"]
    keywords = json.loads((ROOT / "keywords.json").read_text(encoding="utf-8"))
    return stores, keywords


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def raw_path(loc_key: str, keyword: str, page: int) -> Path:
    return RAW_DIR / loc_key / keyword.replace(" ", "_") / f"page{page}.json.gz"


def save_page(db, loc, keyword, page, data, crawled_at, http_status, start_pos):
    """Page status + its rows + its brand ads in ONE transaction: all or nothing."""
    rows = product_rows(data, loc["locality"], keyword, page, start_pos, crawled_at)
    ads = brand_ads(data, loc["locality"], keyword, page)
    last = rows[-1]["position"] if rows else start_pos
    with db:
        db.execute("DELETE FROM rows WHERE locality=? AND keyword=? AND page=?", (loc["locality"], keyword, page))
        db.execute("DELETE FROM brand_ads WHERE locality=? AND keyword=? AND page=?", (loc["locality"], keyword, page))
        db.executemany(f"INSERT INTO rows VALUES ({','.join('?' * len(ROW_COLS))})",
                       [[r[c] for c in ROW_COLS] for r in rows])
        db.executemany("INSERT INTO brand_ads VALUES (?,?,?,?,?,?)",
                       [[a[k] for k in ("locality", "keyword", "page", "widget", "brand", "products")] for a in ads])
        db.execute("INSERT OR REPLACE INTO pages VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (loc["locality"], keyword, page, "done", http_status, None, crawled_at,
                    data.get("totalProductCount"), int(bool(data.get("hasReachedEnd"))), last))
    return len(rows), len(ads)


def mark_failed(db, loc, keyword, page, error):
    with db:
        db.execute("INSERT OR REPLACE INTO pages (locality, keyword, page, status, error) VALUES (?,?,?,?,?)",
                   (loc["locality"], keyword, page, "failed", str(error)))


def crawl() -> bool:
    """Fetch every page not yet done. Returns False if the session expired (crawl stopped)."""
    stores, keywords = load_config()
    db = connect()
    client = None  # created lazily so a fully-done re-run makes no requests
    for loc in stores:
        for kw in keywords:
            start_pos = 0
            for page in range(PAGES):
                done = db.execute("SELECT * FROM pages WHERE locality=? AND keyword=? AND page=? AND status='done'",
                                  (loc["locality"], kw, page)).fetchone()
                if done:
                    start_pos = done["last_position"]
                    if done["has_reached_end"]:
                        break
                    continue
                client = client or Client()
                print(f"{loc['key']:12} {kw:15} page {page} ... ", end="", flush=True)
                try:
                    data, crawled_at, status = client.search(loc["headers"], kw, page)
                except SessionExpired as e:
                    print("\n" + str(e))
                    return False
                except BadResponse as e:
                    print(f"FAILED: {e}")
                    mark_failed(db, loc, kw, page, e)
                    break  # later pages' positions would be wrong without this one
                path = raw_path(loc["key"], kw, page)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(gzip.compress(json.dumps(data).encode()))
                n, ads = save_page(db, loc, kw, page, data, crawled_at, status, start_pos)
                print(f"{n} products, {ads} brand ads, total {data.get('totalProductCount')}")
                start_pos += n
                if data.get("hasReachedEnd"):
                    break
    return True


def reparse():
    """Rebuild rows/brand_ads from raw/ after a parser change. No network."""
    stores, keywords = load_config()
    db = connect()
    with db:
        db.execute("DROP TABLE rows")
        db.execute("DROP TABLE brand_ads")
    db = connect()
    for loc in stores:
        for kw in keywords:
            start_pos = 0
            for rec in db.execute("SELECT * FROM pages WHERE locality=? AND keyword=? AND status='done' ORDER BY page",
                                  (loc["locality"], kw)).fetchall():
                data = json.loads(gzip.decompress(raw_path(loc["key"], kw, rec["page"]).read_bytes()))
                n, _ = save_page(db, loc, kw, rec["page"], data, rec["fetched_at"], rec["http_status"], start_pos)
                start_pos += n
    print("re-parsed raw/ into crawl.db")


def stability(min_age_s: int = 180) -> bool:
    """Re-fetch page 0 of one search per locality (once) and store the top 10 side by side."""
    from datetime import datetime
    import time

    db = connect()
    if db.execute("SELECT 1 FROM stability LIMIT 1").fetchone():
        return True
    stores, keywords = load_config()
    picks = [(stores[i], keywords[k]) for i, k in ((0, 0), (1, 3), (2, 7))]  # protein bar / cold coffee / ice cream
    client = Client()
    for loc, kw in picks:
        first = db.execute("SELECT fetched_at FROM pages WHERE locality=? AND keyword=? AND page=0 AND status='done'",
                           (loc["locality"], kw)).fetchone()
        if not first:
            continue
        age = (datetime.now().astimezone() - datetime.fromisoformat(first["fetched_at"])).total_seconds()
        if age < min_age_s:
            print(f"stability: waiting {min_age_s - age:.0f}s so the re-fetch is a few minutes later")
            time.sleep(min_age_s - age)
        try:
            data, at, _ = client.search(loc["headers"], kw, 0)
        except SessionExpired as e:
            print(e)
            return False
        except BadResponse as e:
            print(f"stability re-fetch failed for {loc['key']} / {kw}: {e}")
            continue
        new = product_rows(data, loc["locality"], kw, 0, 0, at)[:10]
        old = db.execute("SELECT position, product_id, sponsored FROM rows WHERE locality=? AND keyword=? "
                         "AND position<=10 ORDER BY position", (loc["locality"], kw)).fetchall()
        with db:
            for o in old:
                n = new[o["position"] - 1]["product_id"] if o["position"] <= len(new) else None
                db.execute("INSERT INTO stability VALUES (?,?,?,?,?,?,?,?)",
                           (loc["locality"], kw, o["position"], o["product_id"], o["sponsored"], n,
                            first["fetched_at"], at))
        print(f"stability: re-fetched {loc['key']} / {kw}")
    return True


SENSITIVE_KEYS = ("userid", "sessionid", "deviceid", "token", "phone", "email", "customerid")


def _scrub(obj):
    if isinstance(obj, dict):
        return {k: ("REDACTED" if isinstance(v, str) and v and any(s in k.lower().replace("_", "") for s in SENSITIVE_KEYS)
                    else _scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(x) for x in obj]
    return obj


def write_samples(picks):
    """picks: [(loc_key, keyword, page)]. Scrubbed, grids trimmed to 2 items, to raw_samples/."""
    from .session import load_session

    headers, cookies = load_session()
    secrets = [v for k, v in headers.items()
               if any(s in k.lower().replace("_", "").replace("-", "") for s in ("session", "device", "csrf", "xsrf"))]
    secrets += [v for v in cookies.values() if len(v) > 3]
    out_dir = ROOT / "raw_samples"
    out_dir.mkdir(exist_ok=True)
    for loc_key, kw, page in picks:
        path = raw_path(loc_key, kw, page)
        if not path.exists():
            continue
        data = json.loads(gzip.decompress(path.read_bytes()))
        for w in data.get("layout") or []:
            if w.get("widgetId") == "PRODUCT_GRID":
                w["data"]["resolver"]["data"]["items"] = w["data"]["resolver"]["data"]["items"][:2]
        text = json.dumps(_scrub(data), indent=1, ensure_ascii=False)
        for s in secrets:
            text = text.replace(s, "REDACTED")
        (out_dir / f"{loc_key}_{kw.replace(' ', '_')}_page{page}.json").write_text(text, encoding="utf-8")
