"""SQLite access: schema, connection helper and small query helpers (all parameterized)."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

DB_PATH = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    ip_address TEXT NOT NULL UNIQUE,
    device_type TEXT NOT NULL DEFAULT 'Other',
    location TEXT DEFAULT '',
    description TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('online','offline','unknown')),
    response_time_ms REAL,
    packet_loss REAL,
    last_success TEXT,
    last_checked TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS monitoring_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    checked_at TEXT NOT NULL,
    status TEXT NOT NULL,
    response_time_ms REAL,
    packet_loss REAL
);
CREATE INDEX IF NOT EXISTS idx_hist_dev ON monitoring_history(device_id, checked_at);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    severity TEXT NOT NULL CHECK (severity IN ('Critical','Warning','Information')),
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
    dedup_key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','acknowledged','resolved')),
    created_at TEXT NOT NULL,
    acknowledged_at TEXT,
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_alert_key ON alerts(dedup_key, status);
CREATE TABLE IF NOT EXISTS maintenance_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    maintenance_date TEXT NOT NULL,
    technician TEXT NOT NULL,
    issue TEXT NOT NULL,
    resolution TEXT DEFAULT '',
    next_maintenance_date TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS system_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    cpu_percent REAL, ram_percent REAL, ram_used INTEGER, ram_total INTEGER,
    disk_percent REAL, disk_used INTEGER, disk_total INTEGER,
    net_sent INTEGER, net_recv INTEGER,
    internet_ok INTEGER, internet_latency_ms REAL
);
CREATE INDEX IF NOT EXISTS idx_metrics_ts ON system_metrics(ts);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def now():
    """UTC timestamp string used everywhere in the database."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def init_db(path):
    global DB_PATH
    DB_PATH = path
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with connection() as c:
        c.executescript(SCHEMA)


@contextmanager
def connection():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.DatabaseError:
        pass
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_all(sql, args=()):
    with connection() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def query_one(sql, args=()):
    with connection() as c:
        r = c.execute(sql, args).fetchone()
        return dict(r) if r else None


def execute(sql, args=()):
    with connection() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid
