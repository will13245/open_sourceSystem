"""SQLite 访问层：连接、建表、种子数据。

库存与预留记录都只由本服务读写；Node-RED 通过 HTTP 访问，不直接改表。
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent / "data" / "inventory.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku        TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    category   TEXT NOT NULL,
    stock      INTEGER NOT NULL CHECK (stock >= 0),
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0)
);

CREATE TABLE IF NOT EXISTS reservations (
    request_id      TEXT PRIMARY KEY,
    sku             TEXT NOT NULL,
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    status          TEXT NOT NULL,
    remaining_after INTEGER NOT NULL CHECK (remaining_after >= 0),
    rule_version    INTEGER NOT NULL,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (sku) REFERENCES products(sku)
);

CREATE TABLE IF NOT EXISTS rules (
    category     TEXT PRIMARY KEY,
    max_quantity INTEGER NOT NULL CHECK (max_quantity > 0),
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rule_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    category     TEXT NOT NULL,
    max_quantity INTEGER NOT NULL,
    version      INTEGER NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def db_path() -> Path:
    """允许通过环境变量指向测试用数据库。"""
    override = os.getenv("INVENTORY_DB")
    return Path(override) if override else DEFAULT_DB


def connect(path: Path | None = None) -> sqlite3.Connection:
    """返回自动提交模式连接；事务由调用方显式 BEGIN/COMMIT。"""
    target = Path(path) if path else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(target), timeout=5.0, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    row = connection.execute(
        "SELECT value FROM meta WHERE key = 'rules_version'"
    ).fetchone()
    if row is None:
        connection.execute(
            "INSERT INTO meta (key, value) VALUES ('rules_version', '1')"
        )


def get_rules_version(connection: sqlite3.Connection) -> int:
    row = connection.execute(
        "SELECT value FROM meta WHERE key = 'rules_version'"
    ).fetchone()
    return int(row["value"]) if row else 1
