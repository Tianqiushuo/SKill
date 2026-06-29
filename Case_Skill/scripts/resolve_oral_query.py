#!/usr/bin/env python3
"""将用户口语解析为案例搜索请求计划，并可选择执行合并检索。"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from copy import deepcopy
from pathlib import Path
from typing import Any

DEFAULT_FILTERS: dict[str, Any] = {
    "provinces": [],
    "cities": [],
    "industry": [],
    "product": [],
    "scale": [],
    "scale_min": None,
    "scale_max": None,
    "customer_name": "",
}


ROOT = Path(__file__).resolve().parent.parent
MAPPINGS_PATH = ROOT / "oral-mappings.json"


def agent_search_url(base: str) -> str:
    """支持 --base http://host:8001 或 http://host:8001/api 或经 Vite 代理根址。"""
    root = base.rstrip("/")
    if root.endswith("/cases/agent/search"):
        return root
    if root.endswith("/api") or root.endswith("/sf/api"):
        return f"{root}/cases/agent/search"
    for prefix in ("/api", "/sf/api"):
        return f"{root}{prefix}/cases/agent/search"
    return f"{root}/api/cases/agent/search"


def extract_auxiliary(user_text: str, mappings: dict[str, Any]) -> dict[str, Any]:
    config = mappings.get("auxiliary_extractors") or {}
    text = user_text.strip()
    aux: dict[str, Any] = {"provinces": [], "industry": [], "query_append": []}

    def pick(group: str, oral_key: str = "oral") -> list[dict[str, Any]]:
        items = list(config.get(group) or [])
        items.sort(key=lambda x: -max((len(o) for o in x.get(oral_key) or [""]), default=0))
        return items

    for item in pick("regions"):
        if any(o in text for o in (item.get("oral") or [])):
            aux["provinces"].extend(item.get("provinces") or [])
            break
    for item in pick("industries"):
        if any(o in text for o in (item.get("oral") or [])):
            aux["industry"].extend(item.get("industry") or [])
            break
    for item in pick("query_tokens"):
        if any(o in text for o in (item.get("oral") or [])):
            token = (item.get("token") or "").strip()
            if token:
                aux["query_append"].append(token)
    aux["provinces"] = list(dict.fromkeys(aux["provinces"]))
    aux["industry"] = list(dict.fromkeys(aux["industry"]))
    aux["query_append"] = list(dict.fromkeys(aux["query_append"]))
    return aux


def apply_auxiliary(requests: list[dict[str, Any]], aux: dict[str, Any]) -> list[dict[str, Any]]:
    if not aux.get("provinces") and not aux.get("industry") and not aux.get("query_append"):
        return requests
    out: list[dict[str, Any]] = []
    for req in requests:
        merged = deepcopy(req)
        filters = merged.setdefault("filters", deepcopy(DEFAULT_FILTERS))
        if aux.get("provinces"):
            filters["provinces"] = list(dict.fromkeys((filters.get("provinces") or []) + aux["provinces"]))
        if aux.get("industry"):
            filters["industry"] = list(dict.fromkeys((filters.get("industry") or []) + aux["industry"]))
        if aux.get("query_append"):
            append = " ".join(aux["query_append"])
            merged["query"] = f"{merged.get('query') or ''} {append}".strip()
            merged["query_active"] = True
        out.append(merged)
    return out


def maybe_region_prestige_requests(
    entry: dict[str, Any] | None,
    requests: list[dict[str, Any]],
    aux: dict[str, Any],
) -> list[dict[str, Any]]:
    """省份 + 知名度映射：按省 filter_only 拉取，靠 post_filter 筛标签。"""
    if not entry or not aux.get("provinces"):
        return requests
    region_mode = (entry.get("region_compound") or {}).get("strategy")
    if entry.get("category") != "prestige" and region_mode != "province_filter_post_prestige":
        return requests
    if region_mode == "province_filter_post_prestige" or entry.get("category") == "prestige":
        return [
            build_request(
                {
                    "query": "",
                    "query_active": False,
                    "filters": {"provinces": aux["provinces"]},
                },
                case_type=(entry.get("search_plan") or {}).get("type", "standard"),
            )
        ]
    return requests


def finalize_plan(plan: dict[str, Any], aux: dict[str, Any], entry: dict[str, Any] | None = None) -> dict[str, Any]:
    if entry and aux.get("provinces") and entry.get("category") == "prestige":
        plan["requests"] = maybe_region_prestige_requests(entry, plan.get("requests") or [], aux)
        aux = {**aux, "query_append": []}
    plan["auxiliary"] = aux
    plan["requests"] = apply_auxiliary(plan.get("requests") or [], aux)
    return plan


def load_mappings(path: Path | None = None) -> dict[str, Any]:
    p = path or MAPPINGS_PATH
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def normalize_user_text(text: str, config: dict[str, Any]) -> str:
    value = (text or "").strip()
    norm = config.get("query_normalize") or {}
    for ch in norm.get("strip_chars", ""):
        value = value.replace(ch, "")
    for phrase in sorted(norm.get("strip_phrases") or [], key=len, reverse=True):
        value = value.replace(phrase, "")
    for suffix in norm.get("strip_suffixes") or []:
        if value.endswith(suffix):
            value = value[: -len(suffix)]
    return re.sub(r"\s+", " ", value).strip()


def find_mapping(user_text: str, entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    """最长 oral 子串优先匹配。"""
    text = user_text.strip()
    candidates: list[tuple[int, dict[str, Any]]] = []
    for entry in entries:
        if entry.get("status") == "deprecated":
            continue
        for oral in entry.get("oral") or []:
            if oral and oral in text:
                candidates.append((len(oral), entry))
    if not candidates:
        return None
    candidates.sort(key=lambda x: (-x[0], x[1].get("id", "")))
    return candidates[0][1]


def build_request(
    query_spec: dict[str, Any],
    *,
    case_type: str = "standard",
    sort: str = "综合排序",
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    filters = deepcopy(DEFAULT_FILTERS)
    spec_filters = query_spec.get("filters") or {}
    for key in filters:
        if key in spec_filters and spec_filters[key] is not None:
            filters[key] = spec_filters[key]
    return {
        "query": query_spec.get("query", ""),
        "query_active": bool(query_spec.get("query_active", bool(query_spec.get("query")))),
        "type": query_spec.get("type", case_type),
        "filters": filters,
        "sort": query_spec.get("sort", sort),
        "page": query_spec.get("page", page),
        "page_size": query_spec.get("page_size", page_size),
    }


def apply_post_filter(items: list[dict[str, Any]], post_filter: dict[str, Any]) -> list[dict[str, Any]]:
    if not post_filter:
        return items
    fame_any = post_filter.get("fame_or_tags_match_any") or []
    industry_any = post_filter.get("industry_match_any") or []
    mode = post_filter.get("fame_match_mode", "contains")

    def fame_hit(item: dict[str, Any]) -> bool:
        if not fame_any:
            return True
        hay = [str(item.get("fame") or "")]
        hay.extend(str(t) for t in (item.get("tags") or []))
        blob = " ".join(hay)
        if mode == "contains":
            return any(token in blob for token in fame_any)
        return any(token == blob for token in fame_any)

    def industry_hit(item: dict[str, Any]) -> bool:
        if not industry_any:
            return True
        blob = str(item.get("industry") or "")
        return any(token in blob for token in industry_any)

    return [item for item in items if fame_hit(item) and industry_hit(item)]


def resolve_plan(user_text: str, mappings: dict[str, Any]) -> dict[str, Any]:
    entry = find_mapping(user_text, mappings.get("entries") or [])
    normalized = normalize_user_text(user_text, mappings)
    aux = extract_auxiliary(user_text, mappings)
    if not entry:
        plan = {
            "mapping_id": None,
            "mapping_matched": False,
            "user_text": user_text,
            "normalized_remainder": normalized,
            "requests": [
                build_request(
                    {"query": normalized or user_text.strip(), "query_active": True}
                )
            ]
            if (normalized or user_text.strip())
            else [],
            "post_filter": None,
            "merge": "single",
            "sediment_hint": "未命中 oral-mappings.json，检索后可提议沉淀新映射。",
        }
        return finalize_plan(plan, aux, None)

    plan_obj = entry.get("search_plan") or {}
    requests = [
        build_request(q, case_type=plan_obj.get("type", "standard"))
        for q in (plan_obj.get("queries") or [])
    ]
    plan = {
        "mapping_id": entry.get("id"),
        "mapping_matched": True,
        "category": entry.get("category"),
        "description": entry.get("description"),
        "user_text": user_text,
        "normalized_remainder": normalized,
        "targets": entry.get("targets"),
        "requests": requests,
        "post_filter": plan_obj.get("post_filter"),
        "merge": plan_obj.get("merge", plan_obj.get("strategy", "single")),
        "notes": entry.get("notes"),
    }
    return finalize_plan(plan, aux, entry)


def post_json(url: str, payload: dict[str, Any], token: str | None) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def execute_plan(
    base: str,
    plan: dict[str, Any],
    token: str | None,
    page_size: int,
) -> dict[str, Any]:
    merged: dict[int, dict[str, Any]] = {}
    per_request: list[dict[str, Any]] = []
    for req in plan.get("requests") or []:
        payload = deepcopy(req)
        payload["page"] = 1
        payload["page_size"] = max(page_size, payload.get("page_size", 10))
        try:
            result = post_json(agent_search_url(base), payload, token)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {exc.code}: {body}") from exc
        items = result.get("items") or []
        per_request.append(
            {
                "request": payload,
                "total_before_filter": result.get("total", len(items)),
                "items_fetched": len(items),
            }
        )
        for item in items:
            merged[item["id"]] = item

    items = list(merged.values())
    before = len(items)
    items = apply_post_filter(items, plan.get("post_filter") or {})
    return {
        "items": items[:page_size],
        "total": len(items),
        "total_before_post_filter": before,
        "per_request": per_request,
        "post_filter_applied": bool(plan.get("post_filter")),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="口语 → 案例搜索计划")
    parser.add_argument("user_text", help="用户原话")
    parser.add_argument("--base", default="http://127.0.0.1:8001/api", help="API 根地址（含 /api 或裸 host:port）")
    parser.add_argument("--token", default="")
    parser.add_argument("--page-size", type=int, default=10)
    parser.add_argument("--explain", action="store_true", help="只输出计划，不发 HTTP")
    parser.add_argument("--mappings", default=str(MAPPINGS_PATH), help="映射表路径")
    args = parser.parse_args()

    mappings_path = Path(args.mappings)
    mappings = load_mappings(mappings_path)
    plan = resolve_plan(args.user_text, mappings)

    output: dict[str, Any] = {"search_plan": plan}
    if not args.explain:
        if not plan.get("requests"):
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return 1
        try:
            output["result"] = execute_plan(
                args.base, plan, args.token or None, args.page_size
            )
        except (urllib.error.URLError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1

    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
