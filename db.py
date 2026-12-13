"""SQLite layer with automatic, idempotent migrations.

Every table is created if missing, and any column that is missing from an
existing table is added with ALTER TABLE. This fixes the
"no column named drone_id" error on databases created by older versions.
"""
import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.path.join("data", "perimeterai.db")

SCHEMA = {
    "missions": [("name", "TEXT"), ("created_at", "TEXT")],
    "telemetry": [
        ("mission_id", "INTEGER"), ("ts", "TEXT"), ("t_sec", "REAL"),
        ("drone_id", "TEXT"), ("lat", "REAL"), ("lon", "REAL"),
        ("altitude", "REAL"), ("speed", "REAL"), ("battery", "REAL"),
    ],
    "frames": [
        ("mission_id", "INTEGER"), ("video_name", "TEXT"), ("t_sec", "REAL"),
        ("path", "TEXT"), ("description", "TEXT"), ("detections", "TEXT"),
    ],
    "events": [
        ("mission_id", "INTEGER"), ("t_sec", "REAL"), ("source", "TEXT"),
        ("kind", "TEXT"), ("severity", "TEXT"), ("description", "TEXT"),
        ("evidence", "TEXT"),
    ],
    "alerts": [
        ("mission_id", "INTEGER"), ("event_id", "INTEGER"),
        ("severity", "TEXT"), ("message", "TEXT"), ("created_at", "TEXT"),
    ],
}


@contextmanager
def conn():
    os.makedirs("data", exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        for table, cols in SCHEMA.items():
            c.execute(f"CREATE TABLE IF NOT EXISTS {table} "
                      "(id INTEGER PRIMARY KEY AUTOINCREMENT)")
            existing = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            for name, typ in cols:
                if name not in existing:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")


def query(sql, params=()):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def execute(sql, params=()):
    with conn() as c:
        return c.execute(sql, params).lastrowid


def create_mission(name):
    return execute("INSERT INTO missions (name, created_at) VALUES (?, datetime('now'))", (name,))


def add_event(mission_id, t_sec, source, kind, severity, description, evidence=""):
    """Insert an event; medium/high severity events also raise an alert."""
    event_id = execute(
        "INSERT INTO events (mission_id, t_sec, source, kind, severity, description, evidence) "
        "VALUES (?,?,?,?,?,?,?)",
        (mission_id, t_sec, source, kind, severity, description, evidence),
    )
    if severity in ("medium", "high"):
        execute(
            "INSERT INTO alerts (mission_id, event_id, severity, message, created_at) "
            "VALUES (?,?,?,?, datetime('now'))",
            (mission_id, event_id, severity, f"[{kind}] {description}"),
        )
    return event_id


def nearest_telemetry(mission_id, t_sec):
    rows = query(
        "SELECT * FROM telemetry WHERE mission_id=? ORDER BY ABS(t_sec-?) LIMIT 1",
        (mission_id, t_sec),
    )
    return rows[0] if rows else None
