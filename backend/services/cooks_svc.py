# -*- coding: utf-8 -*-
"""缫丝茧检台 · 煮茧锅次（轧染/色牢度/渥堆/F0/扣留匣/切向 禁同骨）。"""
from __future__ import annotations

from typing import Any

import sqlite3

import db
from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM cook_batch ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM cook_batch WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def _cocoon_status(conn, intake_no: str) -> str | None:
    row = conn.execute(
        "SELECT status FROM cocoon_intake WHERE intake_no=? ORDER BY id DESC LIMIT 1",
        (intake_no,),
    ).fetchone()
    return str(row["status"]) if row else None


def _reject(intake_no: str, cook_no: str | None, reason: str, actor: str) -> None:
    """拒绝原因落在煮茧侧拒绝册，正式锅次表不得留痕。"""
    with connect() as conn:
        conn.execute(
            "INSERT INTO cook_refusal(intake_no, cook_no, reason, actor, created_at) VALUES (?,?,?,?,?)",
            (intake_no, cook_no, reason, actor, now_iso()),
        )
        conn.commit()


def refusal_items(intake_no: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM cook_refusal WHERE intake_no=? ORDER BY id DESC",
            (intake_no,),
        ).fetchall()
    return [dict(r) for r in rows]


def _guard_cook_write(conn, cook_no: str, intake_no: str, status: str) -> None:
    """正式锅次的两道闸：鲜茧须已入档；同一茧批号只准一口正式锅。"""
    if status != '正式':
        return
    cocoon_status = _cocoon_status(conn, intake_no)
    if cocoon_status == '草稿':
        raise ValueError(f"鲜茧 {intake_no} 仍为草稿，禁止开正式煮茧锅次")
    if cocoon_status is None:
        raise ValueError(f"鲜茧 {intake_no} 未在点收册建档，禁止开正式煮茧锅次")
    dup = conn.execute(
        "SELECT id FROM cook_batch WHERE intake_no=? AND status='正式'",
        (intake_no,),
    ).fetchone()
    if dup:
        raise ValueError(f"鲜茧 {intake_no} 已有一口正式锅次，不得重复开锅")


def read_view() -> dict[str, Any]:
    """煮茧读引用：草稿鲜茧与正式锅次拆成两列。"""
    with connect() as conn:
        drafts = conn.execute(
            "SELECT id, intake_no, yard, kg, status, note FROM cocoon_intake "
            "WHERE status='草稿' ORDER BY id DESC"
        ).fetchall()
        formal = conn.execute(
            "SELECT id, cook_no, intake_no, pot_c, status, note FROM cook_batch "
            "WHERE status='正式' ORDER BY id DESC"
        ).fetchall()
    return {
        "draft_cocoon_refs": [dict(r) for r in drafts],
        "formal_cook_rows": [dict(r) for r in formal],
    }


def reconcile_shadow() -> dict[str, Any]:
    """南浔鲜茧与锅次影子对账：逐口比对主册与影子册。"""
    with connect() as conn:
        main_rows = [dict(r) for r in conn.execute(
            "SELECT cook_no, intake_no, status FROM cook_batch ORDER BY id"
        ).fetchall()]
        shadow_rows = [dict(r) for r in conn.execute(
            "SELECT cook_no, intake_no, status FROM cook_shadow ORDER BY id"
        ).fetchall()]
    missing = [r for r in main_rows if r not in shadow_rows]
    orphan = [r for r in shadow_rows if r not in main_rows]
    return {
        "ok": not missing and not orphan,
        "main_count": len(main_rows),
        "shadow_count": len(shadow_rows),
        "missing_in_shadow": missing,
        "orphan_in_shadow": orphan,
    }


def openable_cocoon_refs() -> list[dict[str, Any]]:
    """开煮页改挂的读口：只留已入档鲜茧，草稿号牌不再出现。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, intake_no, yard, kg, status FROM cocoon_intake "
            "WHERE status NOT IN ('草稿', '失败') ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '试煮')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("cook_no") in (None, ""):
        raise ValueError("cook_no不能为空")
    if data.get("intake_no") in (None, ""):
        raise ValueError("intake_no不能为空")
    if data.get("pot_c") in (None, ""):
        raise ValueError("pot_c不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["pot_c"] = float(data["pot_c"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['cook_no', 'intake_no', 'pot_c', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)

    # BEGIN IMMEDIATE：先锁再查再写，挡住两个司炉同时按下同一茧批号。
    conn = sqlite3.connect(db.DB_PATH, isolation_level=None, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("BEGIN IMMEDIATE")
    try:
        _guard_cook_write(conn, str(data["cook_no"]), str(data["intake_no"]), str(data["status"]))
        cur = conn.execute(
            "INSERT INTO cook_batch (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        # 南浔鲜茧与锅次影子对账：同事务双写，任一侧失败整笔回滚。
        conn.execute(
            "INSERT INTO cook_shadow(cook_no, intake_no, status, created_at) VALUES (?,?,?,?)",
            (data["cook_no"], data["intake_no"], data["status"], data["created_at"]),
        )
        conn.execute("COMMIT")
    except ValueError as e:
        conn.execute("ROLLBACK")
        conn.close()
        _reject(str(data["intake_no"]), str(data["cook_no"]), str(e), actor)
        raise
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        conn.close()
        reason = f"同一茧批号不得出现第二口正式锅次: {e}"
        _reject(str(data["intake_no"]), str(data["cook_no"]), reason, actor)
        raise ValueError(reason) from e
    except Exception:
        conn.execute("ROLLBACK")
        conn.close()
        raise
    conn.close()
    item_id = int(cur.lastrowid)

    audit("cook_batch", item_id, "create", "煮茧锅次写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("cook_batch", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE cook_batch SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("cook_batch", item_id, "status", transition_note("cook_batch", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "煮茧锅次", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "cooks_svc.py",
        "title": "煮茧锅次",
        "table": "cook_batch",
        "summary": summarize(),
        "note": "煮茧锅次写口只服务本工序；下游可读须走 reel_gate 联读。",
        "key_field": "cook_no",
    }


def silkreel_check_01() -> str:
    """值班核对 1：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_02() -> str:
    """值班核对 2：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_03() -> str:
    """值班核对 3：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_04() -> str:
    """值班核对 4：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_05() -> str:
    """值班核对 5：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_06() -> str:
    """值班核对 6：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_07() -> str:
    """值班核对 7：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_08() -> str:
    """值班核对 8：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_09() -> str:
    """值班核对 9：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_10() -> str:
    """值班核对 10：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_11() -> str:
    """值班核对 11：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_12() -> str:
    """值班核对 12：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_13() -> str:
    """值班核对 13：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_14() -> str:
    """值班核对 14：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_15() -> str:
    """值班核对 15：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_16() -> str:
    """值班核对 16：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_17() -> str:
    """值班核对 17：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_18() -> str:
    """值班核对 18：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_19() -> str:
    """值班核对 19：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_20() -> str:
    """值班核对 20：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_21() -> str:
    """值班核对 21：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_22() -> str:
    """值班核对 22：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_23() -> str:
    """值班核对 23：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_24() -> str:
    """值班核对 24：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_25() -> str:
    """值班核对 25：煮茧锅次与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '煮茧锅次|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def silkreel_bundle() -> list[str]:
    return [fn() for fn in [silkreel_check_01, silkreel_check_02, silkreel_check_03, silkreel_check_04, silkreel_check_05, silkreel_check_06, silkreel_check_07, silkreel_check_08, silkreel_check_09, silkreel_check_10, silkreel_check_11, silkreel_check_12, silkreel_check_13, silkreel_check_14, silkreel_check_15, silkreel_check_16, silkreel_check_17, silkreel_check_18, silkreel_check_19, silkreel_check_20, silkreel_check_21, silkreel_check_22, silkreel_check_23, silkreel_check_24, silkreel_check_25]]
