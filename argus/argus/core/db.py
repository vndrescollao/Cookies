"""Persistencia mínima en SQLite (en producción: Postgres)."""
from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any

from . import config

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS seeds (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, value TEXT NOT NULL,
  verified INTEGER NOT NULL DEFAULT 0, method TEXT, challenge TEXT,
  created_at TEXT NOT NULL, verified_at TEXT
);
CREATE TABLE IF NOT EXISTS scans (
  id TEXT PRIMARY KEY, status TEXT NOT NULL, scope TEXT NOT NULL,
  created_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS findings (
  id TEXT PRIMARY KEY, scan_id TEXT NOT NULL, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS takedowns (
  id TEXT PRIMARY KEY, finding_id TEXT NOT NULL, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL,
  action TEXT NOT NULL, detail TEXT NOT NULL, prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL, signature TEXT NOT NULL
);
"""


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        try:  # migración de bases creadas antes de la credencial de escritura
            _conn.execute("ALTER TABLE emp_connections ADD COLUMN write_env TEXT")
        except sqlite3.OperationalError:
            pass
        try:  # migración: presupuesto usado por cada escaneo (ADR 0017)
            _conn.execute("ALTER TABLE scans ADD COLUMN budget TEXT")
        except sqlite3.OperationalError:
            pass
    return _conn


def execute(sql: str, params: tuple = ()) -> sqlite3.Cursor:
    with _lock:
        cur = conn().execute(sql, params)
        conn().commit()
        return cur


def one(sql: str, params: tuple = ()) -> dict | None:
    with _lock:
        row = conn().execute(sql, params).fetchone()
    return dict(row) if row else None


def all_rows(sql: str, params: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, params).fetchall()]


def put_json(table: str, id_: str, data: dict[str, Any], **cols: str) -> None:
    names = ["id", *cols.keys(), "data"]
    vals = (id_, *cols.values(), json.dumps(data, ensure_ascii=False))
    marks = ",".join("?" * len(names))
    execute(f"INSERT OR REPLACE INTO {table} ({','.join(names)}) VALUES ({marks})", vals)


def reset_for_tests(path) -> None:
    global _conn
    if _conn is not None:
        _conn.close()
    _conn = None
    config.DB_PATH = path


# Tablas de Argus Empresas
SCHEMA_EMPRESAS = """
CREATE TABLE IF NOT EXISTS emp_connections (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL, target TEXT NOT NULL,
  created_at TEXT NOT NULL, datamap TEXT, write_env TEXT
);
CREATE TABLE IF NOT EXISTS emp_actions (id TEXT PRIMARY KEY, connection_id TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS emp_rights (id TEXT PRIMARY KEY, data TEXT NOT NULL);
"""
SCHEMA += SCHEMA_EMPRESAS
