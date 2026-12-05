# -*- coding: utf-8 -*-
"""每个用例独立库文件，避免 services 模块级 DB_PATH 串味。"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("SILKREEL_DATA", str(tmp_path))
    monkeypatch.setenv("LAB_FRONTEND", str(ROOT / "frontend"))
    monkeypatch.syspath_prepend(str(ROOT / "backend"))
    import db
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "silkreel.sqlite3")
    yield
