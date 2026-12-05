# -*- coding: utf-8 -*-
"""联读门闩 · 缫丝茧检台。"""
from __future__ import annotations
from typing import Any
from db import connect


def snapshot(ref: str = "") -> dict[str, Any]:
    with connect() as conn:
        packs = {
        "cocoons": conn.execute("SELECT * FROM cocoon_intake ORDER BY id DESC LIMIT 8").fetchall(),
        "cooks": conn.execute("SELECT * FROM cook_batch ORDER BY id DESC LIMIT 8").fetchall(),
        "brushings": conn.execute("SELECT * FROM brushing_desk ORDER BY id DESC LIMIT 8").fetchall(),
        "deniers": conn.execute("SELECT * FROM denier_test ORDER BY id DESC LIMIT 8").fetchall(),
        "drops": conn.execute("SELECT * FROM drop_end ORDER BY id DESC LIMIT 8").fetchall(),
        "splices": conn.execute("SELECT * FROM splice_desk ORDER BY id DESC LIMIT 8").fetchall(),
        "reels": conn.execute("SELECT * FROM small_reel ORDER BY id DESC LIMIT 8").fetchall(),
        "tags": conn.execute("SELECT * FROM qc_tag ORDER BY id DESC LIMIT 8").fetchall(),
        }
    out = {k: [dict(r) for r in rows] for k, rows in packs.items()}
    from services.cocoons_svc import draft_intake_refs, formal_intake_refs

    draft_refs = draft_intake_refs()
    openable = formal_intake_refs()
    checks = []
    for k, rows in out.items():
        ok = bool(rows)
        detail = ("已有记录" if ok else "尚无记录") + (f" · 引用={ref}" if ref else "")
        if k == "cooks" and draft_refs:
            # 煮茧就绪灯：草稿鲜茧在册时不得报可下锅。
            ok = False
            detail = "草稿鲜茧未入档，禁止开正式煮茧锅次：" + "、".join(
                str(r.get("intake_no")) for r in draft_refs
            )
        checks.append({"title": k, "ok": ok, "detail": detail})
    checks.append({
        "title": "cook_gate",
        "ok": not draft_refs,
        "detail": (
            "鲜茧点收含草稿章，草稿鲜茧禁开煮茧锅次" if draft_refs else "鲜茧点收无草稿，正式锅次可开"
        ),
    })
    from services.rules import rules_bundle
    return {
        "ref": ref,
        "pages": out,
        "cook_openable": openable,
        "cook_draft_refs": draft_refs,
        "rules": rules_bundle(),
        "readiness": {
            "summary_zh": "联读齐套概览（草稿鲜茧禁开煮茧锅次）",
            "checks": checks,
        },
    }


def triage() -> dict[str, Any]:
    items = []
    snap = snapshot()
    for c in snap["readiness"]["checks"]:
        if not c["ok"]:
            items.append({"kind": "缺册", "ref": c["title"], "text": c["detail"]})
    from services.rules import all_rule_entries
    for e in all_rule_entries():
        if e.get("status") in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配", "失败"}:
            items.append({"kind": "规则提示", "ref": e["slug"], "text": e["hint"]})
    return {"count": len(items), "items": items}


def board() -> dict[str, Any]:
    t = triage()
    from services.rules import rules_bundle
    return {"title": '缫丝茧检台', "triage": t, "chain": '鲜茧点收 → 煮茧锅次 → 索绪台 → 纤度检定 → 切断落绪 → 捻接台 → 小籰成绞 → 公检标签', "rules": rules_bundle()}
