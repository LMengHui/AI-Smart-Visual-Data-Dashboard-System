import os
import sqlite3
import threading
from contextlib import contextmanager

from .. import config

_local = threading.local()
_write_lock = threading.RLock()


def _open():
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH, timeout=20, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def get():
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = _open()
        _local.conn = conn
    return conn


def reset():
    conn = getattr(_local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except sqlite3.Error:
            pass
    _local.conn = None


def query(sql, params=()):
    cursor = get().execute(sql, params)
    rows = cursor.fetchall()
    return [dict(row) for row in rows]


def one(sql, params=()):
    cursor = get().execute(sql, params)
    row = cursor.fetchone()
    return dict(row) if row else None


def scalar(sql, params=(), default=None):
    cursor = get().execute(sql, params)
    row = cursor.fetchone()
    if not row:
        return default
    value = row[0]
    return default if value is None else value


def column(sql, params=()):
    cursor = get().execute(sql, params)
    return [row[0] for row in cursor.fetchall()]


def execute(sql, params=()):
    with _write_lock:
        cursor = get().execute(sql, params)
        get().commit()
        return cursor


def insert(sql, params=()):
    with _write_lock:
        cursor = get().execute(sql, params)
        get().commit()
        return cursor.lastrowid


def change(sql, params=()):
    with _write_lock:
        cursor = get().execute(sql, params)
        get().commit()
        return cursor.rowcount


def many(sql, rows):
    if not rows:
        return 0
    with _write_lock:
        cursor = get().executemany(sql, rows)
        get().commit()
        return cursor.rowcount


@contextmanager
def transaction():
    conn = get()
    with _write_lock:
        conn.execute("BEGIN")
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        else:
            conn.commit()


def table_exists(name):
    row = one("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,))
    return row is not None


def table_columns(name):
    try:
        rows = query("PRAGMA table_info(%s)" % name)
    except sqlite3.Error:
        return []
    return [row["name"] for row in rows]


def drop_table(name):
    if not name.startswith("ds_"):
        raise ValueError("仅允许删除业务数据表")
    with _write_lock:
        get().execute("DROP TABLE IF EXISTS %s" % name)
        get().commit()


def vacuum_into(target):
    path = os.path.abspath(target)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = get()
    with _write_lock:
        conn.execute("VACUUM INTO ?", (path,))
    return path


def stats():
    page_count = scalar("PRAGMA page_count", default=0)
    page_size = scalar("PRAGMA page_size", default=0)
    size = (page_count or 0) * (page_size or 0)
    return {
        "path": config.DB_PATH,
        "bytes": size,
        "tables": scalar("SELECT COUNT(1) FROM sqlite_master WHERE type='table'", default=0),
        "journal": scalar("PRAGMA journal_mode", default=""),
    }
