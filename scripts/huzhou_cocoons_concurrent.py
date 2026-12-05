# -*- coding: utf-8 -*-
"""湖州鲜茧并发双请求脚本。

两个独立 HTTP 会话（各自独立 X-Silkreel-Token）同时按下同一茧批号
的正式煮茧，验证库里只出现一口正式锅次。

用法：
    python scripts/huzhou_cocoons_concurrent.py http://127.0.0.1:14000
"""
from __future__ import annotations

import json
import sys
import threading
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:14000").rstrip("/")
INTAKE_NO = sys.argv[2] if len(sys.argv) > 2 else "INTA-HZ-77"
PASS = "silkreel"


def call(method: str, path: str, token: str | None = None, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Silkreel-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def login(username="dispatcher"):
    st, body = call("POST", "/api/login", body={"username": username, "password": PASS})
    assert st == 200 and body.get("token"), (st, body)
    return body["token"]


def main() -> int:
    t1, t2 = login(), login()  # 两次登录 = 两个独立会话/令牌
    st, cocoon = call("GET", "/api/cocoons", token=t1)
    if not any(r["intake_no"] == INTAKE_NO for r in cocoon.get("items", [])):
        call("POST", "/api/cocoons", token=t1, body={
            "intake_no": INTAKE_NO, "yard": "湖州釜", "kg": 10.0,
            "status": "正式", "note": "并发脚本夹具",
        })

    results: dict[str, tuple[int, dict]] = {}
    started = threading.Barrier(2)

    def fire(name, token, cook_no):
        started.wait(timeout=5)
        results[name] = call("POST", "/api/cooks", token=token, body={
            "cook_no": cook_no, "intake_no": INTAKE_NO, "pot_c": 100, "status": "正式",
        })

    a = threading.Thread(target=fire, args=("A", t1, "COOK-HZ-77A"))
    b = threading.Thread(target=fire, args=("B", t2, "COOK-HZ-77B"))
    a.start(); b.start(); a.join(); b.join()

    st, items = call("GET", "/api/cooks", token=t1)
    formal = [r for r in items.get("items", []) if r["intake_no"] == INTAKE_NO and r["status"] == "正式"]
    st_r, refusals = call("GET", "/api/cooks/refusals?intake_no=" + INTAKE_NO, token=t1)
    st_s, recon = call("GET", "/api/cooks/reconcile", token=t1)

    ok = len(formal) == 1 and sum(1 for v in results.values() if v[0] == 200) == 1 \
        and recon.get("ok") is True and len(refusals.get("items", [])) >= 1

    print(json.dumps({
        "sessions": {"A": results.get("A", [None, {}])[0], "B": results.get("B", [None, {}])[0]},
        "errors": {k: v[1].get("error") for k, v in results.items() if v[0] != 200},
        "formal_rows": len(formal),
        "refusal_rows": len(refusals.get("items", [])),
        "reconcile": {"ok": recon.get("ok"), "main": recon.get("main_count"), "shadow": recon.get("shadow_count")},
        "passed": ok,
    }, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
