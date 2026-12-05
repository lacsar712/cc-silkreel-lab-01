# -*- coding: utf-8 -*-
"""甲 · 草稿鲜茧禁开煮茧正式锅次（SR-辑里-03）。

红测预期：当前 create_item 完全不看鲜茧档状态，草稿鲜茧直接生成
正式煮茧锅次 —— 本文件在复现阶段必须先失败。
"""
from pathlib import Path

import pytest


def _boot(tmp_path, monkeypatch):
    monkeypatch.setenv("SILKREEL_DATA", str(tmp_path))
    monkeypatch.setenv("LAB_FRONTEND", str(Path(__file__).resolve().parents[1] / "frontend"))
    from seed import seed_data
    seed_data()


def _cook_items():
    from services import cooks_svc
    return cooks_svc.list_items(500)


def _formal_cooks(intake_no: str):
    return [r for r in _cook_items() if r.get("intake_no") == intake_no and r.get("status") == "正式"]


def test_draft_cocoon_cannot_open_formal_cook(tmp_path, monkeypatch):
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, cooks_svc

    intake = cocoons_svc.create_item(
        {"intake_no": "INTA-JL-03", "yard": "辑里棚", "kg": 9.0, "status": "草稿", "note": "草稿章"},
        "dispatcher",
    )
    assert intake["status"] == "草稿"
    before = len(_formal_cooks("INTA-JL-03"))

    # 对着这枚草稿鲜茧键按正式煮茧：必须拒绝
    with pytest.raises(ValueError) as ei:
        cooks_svc.create_item(
            {"cook_no": "COOK-JL-03A", "intake_no": "INTA-JL-03", "pot_c": 101, "status": "正式"},
            "dispatcher",
        )
    reason = str(ei.value)
    assert "草稿" in reason, reason

    # 正式煮茧行数保持原样
    assert len(_formal_cooks("INTA-JL-03")) == before == 0
    # 鲜茧章仍是草稿
    assert cocoons_svc.get_item(intake["id"])["status"] == "草稿"


def test_refusal_reason_lands_in_cook_detail(tmp_path, monkeypatch):
    _boot(tmp_path, monkeypatch)
    from db import connect
    from services import cocoons_svc, cooks_svc

    cocoons_svc.create_item(
        {"intake_no": "INTA-JL-03B", "yard": "辑里棚", "kg": 7.0, "status": "草稿", "note": "草稿章"},
        "dispatcher",
    )
    with pytest.raises(ValueError):
        cooks_svc.create_item(
            {"cook_no": "COOK-JL-03B", "intake_no": "INTA-JL-03B", "pot_c": 100, "status": "正式"},
            "dispatcher",
        )
    # 拒绝原因必须写进煮茧侧可查的拒绝台账/详情
    assert len(cooks_svc.refusal_items("INTA-JL-03B")) >= 1
    reason = cooks_svc.refusal_items("INTA-JL-03B")[0]["reason"]
    assert "草稿" in reason
    # 拒绝只进拒绝册，不进正式锅次表
    assert len(_formal_cooks("INTA-JL-03B")) == 0
    with connect() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS c FROM cook_batch WHERE intake_no=? AND cook_no=?",
            ("INTA-JL-03B", "COOK-JL-03B"),
        ).fetchone()["c"]
    assert n == 0


def test_non_draft_cocoon_still_opens(tmp_path, monkeypatch):
    """闸只拦草稿，不误伤已入档鲜茧。"""
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, cooks_svc

    cocoons_svc.create_item(
        {"intake_no": "INTA-JL-03C", "yard": "辑里棚", "kg": 6.0, "status": "正式", "note": "已入档"},
        "dispatcher",
    )
    item = cooks_svc.create_item(
        {"cook_no": "COOK-JL-03C", "intake_no": "INTA-JL-03C", "pot_c": 100, "status": "正式"},
        "dispatcher",
    )
    assert item["status"] == "正式"
    assert len(_formal_cooks("INTA-JL-03C")) == 1


def test_cook_read_side_splits_draft_and_formal(tmp_path, monkeypatch):
    """煮茧读引用把草稿鲜茧与正式锅次拆成两列，读口只留已入档鲜茧。"""
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, cooks_svc

    cocoons_svc.create_item(
        {"intake_no": "INTA-JL-03D", "yard": "辑里棚", "kg": 5.0, "status": "草稿", "note": "草稿章"},
        "dispatcher",
    )
    view = cooks_svc.read_view()
    assert [r["intake_no"] for r in view.get("draft_cocoon_refs", []) if r["intake_no"] == "INTA-JL-03D"]
    assert view.get("formal_cook_rows") is not None
    # 读口（开煮页引用集合）只留已入档鲜茧，草稿号牌不出现
    visible = cooks_svc.openable_cocoon_refs()
    assert "INTA-JL-03D" not in [r["intake_no"] for r in visible]
