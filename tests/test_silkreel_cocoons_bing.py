# -*- coding: utf-8 -*-
"""丙 · 同一茧批号不得被两个司炉并发开成两口正式锅（SR-辑里-03）。

红测预期：cooks_svc.create_item 先查后写且无唯一约束，
两个会话抢同一茧批号会各写一行 —— 本文件在复现阶段必须先失败。
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pytest


def _boot(tmp_path, monkeypatch):
    monkeypatch.setenv("SILKREEL_DATA", str(tmp_path))
    monkeypatch.setenv("LAB_FRONTEND", str(Path(__file__).resolve().parents[1] / "frontend"))
    from seed import seed_data
    seed_data()


def _formal_rows(intake_no):
    from services import cooks_svc
    return [r for r in cooks_svc.list_items(500) if r.get("intake_no") == intake_no and r.get("status") == "正式"]


def test_two_firemen_same_intake_only_one_formal(tmp_path, monkeypatch):
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, cooks_svc

    cocoons_svc.create_item(
        {"intake_no": "INTA-BING-01", "yard": "辑里棚", "kg": 10.0, "status": "正式", "note": "已入档"},
        "dispatcher",
    )

    def fire(cook_no):
        try:
            cooks_svc.create_item(
                {"cook_no": cook_no, "intake_no": "INTA-BING-01", "pot_c": 100, "status": "正式"},
                "dispatcher",
            )
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(fire, ["COOK-BING-01A", "COOK-BING-01B"]))
    # 两个会话都按下去，最多一个成功；库里只能有一行正式锅次
    assert sum(1 for r in results if r) <= 1, results
    assert len(_formal_rows("INTA-BING-01")) == 1


def test_second_formal_is_refused_with_reason(tmp_path, monkeypatch):
    """串行复现同一茧批号第二口正式锅必须被拒且留拒绝原因。"""
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, cooks_svc

    cocoons_svc.create_item(
        {"intake_no": "INTA-BING-02", "yard": "辑里棚", "kg": 10.0, "status": "正式", "note": "已入档"},
        "dispatcher",
    )
    cooks_svc.create_item(
        {"cook_no": "COOK-BING-02A", "intake_no": "INTA-BING-02", "pot_c": 100, "status": "正式"},
        "dispatcher",
    )
    with pytest.raises(ValueError) as ei:
        cooks_svc.create_item(
            {"cook_no": "COOK-BING-02B", "intake_no": "INTA-BING-02", "pot_c": 100, "status": "正式"},
            "dispatcher",
        )
    assert "正式" in str(ei.value)
    assert len(_formal_rows("INTA-BING-02")) == 1
    assert len(cooks_svc.refusal_items("INTA-BING-02")) >= 1


def test_trial_cook_not_blocked_by_formal_gate(tmp_path, monkeypatch):
    """闸只管正式锅次；试煮档仍按原规则可写，避免误伤。"""
    _boot(tmp_path, monkeypatch)
    from services import cocoons_svc, cooks_svc

    cocoons_svc.create_item(
        {"intake_no": "INTA-BING-03", "yard": "辑里棚", "kg": 5.0, "status": "正式", "note": "已入档"},
        "dispatcher",
    )
    item = cooks_svc.create_item(
        {"cook_no": "COOK-BING-03T", "intake_no": "INTA-BING-03", "pot_c": 98, "status": "试煮"},
        "dispatcher",
    )
    assert item["status"] == "试煮"
