"""SQLite lokal: artikel, sumber RSS, skor harian, dan log benchmark."""
import sqlite3, threading, time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "news.db"
_lock = threading.Lock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(id INTEGER PRIMARY KEY, name TEXT, url TEXT UNIQUE, enabled INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS articles(
  id INTEGER PRIMARY KEY, guid TEXT UNIQUE, url TEXT, title TEXT, summary TEXT, source TEXT,
  published_ts REAL, day TEXT, hour INTEGER, label TEXT, score REAL, created_ts REAL);
CREATE INDEX IF NOT EXISTS idx_art_day ON articles(day, label);
CREATE INDEX IF NOT EXISTS idx_art_url ON articles(url);
CREATE TABLE IF NOT EXISTS daily_scores(day TEXT PRIMARY KEY, positive INT, neutral INT, negative INT, total INT, idx REAL);
CREATE TABLE IF NOT EXISTS benchmarks(
  id INTEGER PRIMARY KEY, ts REAL, kind TEXT, mode TEXT, workers INT, n_items INT, seconds REAL, throughput REAL);
"""

def init():
    global _conn
    _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    _conn.execute("PRAGMA journal_mode=WAL")
    _conn.executescript(SCHEMA)
    _conn.commit()

def query(sql, args=()):
    with _lock:
        cur = _conn.execute(sql, args)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

def execute(sql, args=()):
    with _lock:
        cur = _conn.execute(sql, args)
        _conn.commit()
        return cur

def article_exists(guid, url):
    return bool(query("SELECT 1 FROM articles WHERE guid=? OR (url<>'' AND url=?) LIMIT 1", (guid, url)))

def insert_article(a, label, score):
    lt = time.localtime(a["ts"])
    cur = execute(
        "INSERT OR IGNORE INTO articles(guid,url,title,summary,source,published_ts,day,hour,label,score,created_ts)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (a["guid"], a["url"], a["title"], a["summary"], a["source"], a["ts"],
         time.strftime("%Y-%m-%d", lt), lt.tm_hour, label, score, time.time()))
    if cur.rowcount == 0:
        return None
    return dict(id=cur.lastrowid, title=a["title"], url=a["url"], source=a["source"],
                published_ts=a["ts"], label=label, score=score, day=time.strftime("%Y-%m-%d", lt))

def save_daily(s):
    execute("INSERT OR REPLACE INTO daily_scores VALUES(?,?,?,?,?,?)",
            (s["date"], s["pos"], s["neu"], s["neg"], s["total"], s["index"]))

def log_benchmark(kind, mode, workers, n, seconds):
    execute("INSERT INTO benchmarks(ts,kind,mode,workers,n_items,seconds,throughput) VALUES(?,?,?,?,?,?,?)",
            (time.time(), kind, mode, workers, n, seconds, n / seconds if seconds else 0))
