#!/usr/bin/env python3
"""调用案例助手 Agent SQL 填槽检索接口。用法见 --help。"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any


def build_payload(args: argparse.Namespace) -> dict[str, Any]:
    industry_major_in = (
        [x.strip() for x in args.industry_major_in.split(",") if x.strip()]
        if args.industry_major_in
        else []
    )
    payload: dict[str, Any] = {
        "user_text": args.user_text or "",
        "reasoning": args.reasoning or "",
        "type": args.type,
        "sort": args.sort,
        "page": args.page,
        "page_size": args.page_size,
    }
    if args.province:
        payload["province_core"] = args.province.strip()
    if args.city:
        payload["city_like"] = args.city.strip()
    if args.industry:
        payload["industry_like"] = args.industry.strip()
    if industry_major_in:
        payload["industry_major_in"] = industry_major_in
    if args.product:
        payload["product_filter"] = args.product.strip()
    if args.solution:
        payload["solution_like"] = args.solution.strip()
    if args.requirements:
        payload["requirements_like"] = args.requirements.strip()
    if args.keyword:
        payload["keyword"] = args.keyword.strip()
    if args.customer:
        payload["customer_like"] = args.customer.strip()
    if args.device_min is not None:
        payload["device_min"] = args.device_min
    if args.device_max is not None:
        payload["device_max"] = args.device_max
    if args.scale_bucket:
        payload["scale_bucket"] = args.scale_bucket.strip()
    if args.prestige_l2:
        payload["prestige_l2"] = args.prestige_l2.strip()
    if args.prestige_domain:
        payload["prestige_domain"] = args.prestige_domain.strip()
    return payload


def agent_sql_search_url(base: str) -> str:
    root = base.rstrip("/")
    if root.endswith("/cases/agent/sql-search"):
        return root
    if root.endswith("/api") or root.endswith("/sf/api"):
        return f"{root}/cases/agent/sql-search"
    return f"{root}/api/cases/agent/sql-search"


def post_json(url: str, payload: dict[str, Any], token: str | None) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_json(url: str, token: str | None) -> dict[str, Any]:
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="案例助手 Agent SQL 填槽检索")
    parser.add_argument("--base", default="http://127.0.0.1:8001/api", help="API 根地址")
    parser.add_argument("--user-text", default="", help="用户原始问题")
    parser.add_argument("--reasoning", default="", help="填槽依据")
    parser.add_argument("--type", choices=("standard", "nonstandard"), default="standard")
    parser.add_argument("--province", help="省份")
    parser.add_argument("--city", help="城市")
    parser.add_argument("--industry", help="行业 LIKE")
    parser.add_argument("--industry-major-in", help="行业大类 IN，逗号分隔，如 普教,高教")
    parser.add_argument("--product", help="产品筛选")
    parser.add_argument("--solution", help="方案正文关键词")
    parser.add_argument("--requirements", help="需求正文关键词")
    parser.add_argument("--keyword", help="全文关键词（慎用教育等）")
    parser.add_argument("--customer", help="客户名")
    parser.add_argument("--device-min", type=int, default=None)
    parser.add_argument("--device-max", type=int, default=None)
    parser.add_argument("--scale-bucket", help="规模档位")
    parser.add_argument("--prestige-l2", help="知名度 L2")
    parser.add_argument("--prestige-domain", help="知名度领域")
    parser.add_argument("--sort", default="综合排序", choices=("综合排序", "按照规模排序"))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--page-size", type=int, default=10)
    parser.add_argument("--token", default="")
    parser.add_argument("--schema", action="store_true")
    parser.add_argument("--payload-only", action="store_true")
    args = parser.parse_args()

    token = args.token or None
    base = args.base.rstrip("/")

    if args.schema:
        url = agent_sql_search_url(base).replace("/sql-search", "/schema")
        print(json.dumps(get_json(url, token), ensure_ascii=False, indent=2))
        return 0

    payload = build_payload(args)
    if args.payload_only:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    try:
        result = post_json(agent_sql_search_url(base), payload, token)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"HTTP {exc.code}: {body}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"连接失败: {exc.reason}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
