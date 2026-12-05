# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("SILKREEL_DATA") or "/data")
DB_PATH = DATA / "silkreel.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cocoon_intake(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intake_no TEXT NOT NULL,
  yard TEXT NOT NULL,
  kg REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cook_batch(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cook_no TEXT NOT NULL,
  intake_no TEXT NOT NULL,
  pot_c REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS brushing_desk(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  brush_no TEXT NOT NULL,
  cook_no TEXT NOT NULL,
  ends_n REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS denier_test(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  denier_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  denier REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS drop_end(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  drop_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  breaks_n REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS splice_desk(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  splice_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  joints REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS small_reel(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reel_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  hank_m REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS qc_tag(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tag_no TEXT NOT NULL,
  reel_no TEXT NOT NULL,
  tag_code TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cook_refusal(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intake_no TEXT NOT NULL,
  cook_no TEXT,
  reason TEXT NOT NULL,
  actor TEXT,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS cook_shadow(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cook_no TEXT NOT NULL,
  intake_no TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        # 同一茧批号只允许一口正式煮茧锅次；并发写入的最后一道库闸。
        try:
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_cook_batch_formal_intake "
                "ON cook_batch(intake_no) WHERE status='正式'"
            )
        except sqlite3.IntegrityError:
            # 历史库若已有重复正式锅次，保留存量；服务层事务仍会拦住新增。
            pass
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
