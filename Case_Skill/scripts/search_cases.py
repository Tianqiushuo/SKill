#!/usr/bin/env python3
"""调用案例助手 Agent 搜索接口。用法见 --help。"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any


def build_payload(args: argparse.Namespace) -> dict[str, Any]:
    provinces = [p.strip() for p in args.province.split(",") if p.strip()] if args.province else []
    cities = [c.strip() for c in args.city.split(",") if c.strip()] if args.city else []
    industry = [i.strip() for i in args.industry.split(",") if i.strip()] if args.industry else []
    product = [p.strip() for p in args.product.split(",") if p.strip()] if args.product else []
    scale = [s.strip() for s in args.scale.split(",") if s.strip()] if args.scale else []

    return {
        "query": args.query or "",
        "query_active": bool(args.query_active),
        "type": args.type,
        "filters": {
            "provinces": provinces,
            "cities": cities,
            "industry": industry,
            "product": product,
            "scale": scale,
            "scale_min": args.scale_min,
            "scale_max": args.scale_max,
            "customer_name": (args.customer_name or "").strip(),
        },
        "sort": args.sort,
        "page": args.page,
        "page_size": args.page_size,
    }


def agent_search_url(base: str) -> str:
    root = base.rstrip("/")
    if root.endswith("/cases/agent/search"):
        return root
    if root.endswith("/api") or root.endswith("/sf/api"):
        return f"{root}/cases/agent/search"
    return f"{root}/api/cases/agent/search"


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
    parser = argparse.ArgumentParser(description="案例助手 Agent 搜索")
    parser.add_argument("--base", default="http://127.0.0.1:8001/api", help="API 根地址，无尾斜杠")
    parser.add_argument("--query", default="", help="检索关键词")
    parser.add_argument("--query-active", action="store_true", help="启用智能全文检索")
    parser.add_argument("--type", choices=("standard", "nonstandard"), default="standard")
    parser.add_argument("--province", help="逗号分隔省份")
    parser.add_argument("--city", help="逗号分隔城市")
    parser.add_argument("--industry", help="逗号分隔行业")
    parser.add_argument("--product", help="逗号分隔产品")
    parser.add_argument("--scale", help="规模档位，逗号分隔")
    parser.add_argument("--scale-min", type=int, default=None)
    parser.add_argument("--scale-max", type=int, default=None)
    parser.add_argument("--customer-name", default="")
    parser.add_argument("--sort", default="综合排序", choices=("综合排序", "按照规模排序"))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--page-size", type=int, default=10)
    parser.add_argument("--token", default="", help="可选 Bearer token")
    parser.add_argument("--schema", action="store_true", help="仅拉取 agent/schema")
    parser.add_argument("--taxonomy", action="store_true", help="仅拉取 taxonomy/filters")
    parser.add_argument("--payload-only", action="store_true", help="只打印请求 JSON，不发 HTTP")
    args = parser.parse_args()

    token = args.token or None
    base = args.base.rstrip("/")

    if args.schema:
        print(json.dumps(get_json(agent_search_url(base).replace("/agent/search", "/agent/schema"), token), ensure_ascii=False, indent=2))
        return 0
    if args.taxonomy:
        print(json.dumps(get_json(agent_search_url(base).replace("/agent/search", "/taxonomy/filters"), token), ensure_ascii=False, indent=2))
        return 0

    payload = build_payload(args)
    if args.payload_only:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    url = agent_search_url(base)
    try:
        result = post_json(url, payload, token)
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
