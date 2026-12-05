# -*- coding: utf-8 -*-
"""乙 · 煮茧就绪灯不得把草稿鲜茧标成可以下锅（SR-辑里-03）。

红测预期：当前 readiness 只按「有记录」亮灯，草稿鲜茧照样
显示可继续 —— 本文件在复现阶段必须先失败。
"""
from pathlib import Path

import pytest


def _boot(tmp_path, monkeypatch):
    monkeypatch.setenv("SILKREEL_DATA", str(tmp_path))
    monkeypatch.setenv("LAB_FRONTEND", str(Path(__file__).resolve().parents[1] / "frontend"))
    from seed import seed_data
    seed_data()


def _cook_light(checks):
    for c in checks:
        if c.get("title") == "cooks":
            return c
    raise AssertionError("readiness 缺少 cooks 灯位")


def test_readiness_lamp_flags_draft_cocoon(tmp_path, monkeypatch):
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, reel_gate

    cocoons_svc.create_item(
        {"intake_no": "INTA-YI-01", "yard": "辑里棚", "kg": 8.0, "status": "草稿", "note": "草稿章"},
        "dispatcher",
    )
    snap = reel_gate.snapshot("SR-辑里-03")
    cook = _cook_light(snap["readiness"]["checks"])
    # 草稿鲜茧在册时，煮茧就绪灯不能报可继续
    assert cook["ok"] is False, cook
    assert "草稿" in (cook.get("detail") or "") or "草稿" in (cook.get("reason") or ""), cook


def test_lamp_is_ok_when_only_formal_cocoon(tmp_path, monkeypatch):
    """只有已入档鲜茧时灯可亮，防止一刀切把整页钉死。"""
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, reel_gate

    # 种子基线自带 INTA-01 草稿：先入档，才能验证「无草稿则灯亮」。
    for row in cocoons_svc.list_items(500):
        if row["intake_no"] == "INTA-01" and row["status"] == "草稿":
            cocoons_svc.update_status(row["id"], "正式", "dispatcher")
    cocoons_svc.create_item(
        {"intake_no": "INTA-YI-02", "yard": "辑里棚", "kg": 8.0, "status": "正式", "note": "已入档"},
        "dispatcher",
    )
    snap = reel_gate.snapshot("SR-辑里-03")
    cook = _cook_light(snap["readiness"]["checks"])
    assert cook["ok"] is True, cook


def test_draft_cocoon_excluded_from_openable_set(tmp_path, monkeypatch):
    """读口改挂后草稿号牌不再出现在可开煮集合。"""
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, reel_gate

    cocoons_svc.create_item(
        {"intake_no": "INTA-YI-03", "yard": "辑里棚", "kg": 4.0, "status": "草稿", "note": "草稿章"},
        "dispatcher",
    )
    snap = reel_gate.snapshot("SR-辑里-03")
    assert snap.get("cook_openable") is not None
    assert "INTA-YI-03" not in [r["intake_no"] for r in snap["cook_openable"]]
