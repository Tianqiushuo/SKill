#!/usr/bin/env python3
"""批量执行口语测试查询。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from resolve_oral_query import execute_plan, load_mappings, resolve_plan

BASE = "http://127.0.0.1:8001/api"
QUERIES = [
    "一流高校案例",
    "制造业合作案例",
    "北京地区央国企合作案例",
]


def main() -> int:
    mappings = load_mappings()
    for q in QUERIES:
        print("=" * 60)
        print("QUERY:", q)
        plan = resolve_plan(q, mappings)
        print("mapping_id:", plan.get("mapping_id"))
        print("auxiliary:", json.dumps(plan.get("auxiliary"), ensure_ascii=False))
        print("requests:", len(plan.get("requests") or []))
        if plan.get("requests"):
            print("sample_request:", json.dumps(plan["requests"][0], ensure_ascii=False))
        result = execute_plan(BASE, plan, None, 10)
        print("total:", result.get("total"), "before_post_filter:", result.get("total_before_post_filter"))
        for item in result.get("items") or []:
            print(
                f"  id={item['id']} fame={item.get('fame')} industry={item.get('industry')} "
                f"name={item.get('name', '')[:36]}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
