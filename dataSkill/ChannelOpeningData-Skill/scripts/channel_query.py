# -*- coding: utf-8 -*-
"""
渠道运营列表：意图识别 → 取 logintoken →（若有任一业务筛选项）解析 Area/Trade 并 POST 列表。
依赖标准库 only。基址可通过环境变量覆盖，见 DEFAULTS。

登录工号：源码常量 **必填写死**（防漏传/命令行伪造）；**上线前**改为配置、密钥库或显式安全入参，勿长期硬编码。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

# --- 默认可用环境变量覆盖 ---
# 登录 crmLogin 必填工号：暂写死，不提供「不传参则默认」的 CLI 行为；上线前替换为配置/安全来源。
EMPLOYEE_NO = "61985"

DEFAULTS = {
    "CRM_LOGIN_URL_TEMPLATE": "https://filebase.sundray.com/sf/api/report/crmLogin?employeeNo={employee_no}&sf_request_type=fetch",
    "CRM_AREA_URL_TEMPLATE": "http://200.200.0.76/sd/index.php/api/agent/getCrmArea?areaName={q}",
    "CRM_TRADE_URL_TEMPLATE": "http://200.200.0.76/sd/index.php/api/agent/getCrmTrade?tradeName={q}",
    "CRM_CHANNEL_LIST_URL": "http://crm.sundray.com/ApiCore/SalesChannel/GetChannelOperationList",
}

_DEFAULT_AUDIT_LOG = Path(__file__).resolve().parent / "channel_query_audit.log"
# 与脚本同目录，随 Skill 分发；勿提交仓库（见 scripts/.gitignore）
_TOKEN_CACHE_PATH = Path(__file__).resolve().parent / ".crm_token_cache.json"


def _mask_employee_no(emp: str) -> str:
    emp = emp.strip()
    if len(emp) > 4:
        return emp[:2] + "***" + emp[-2:]
    return "****"


def audit_log_params(op: str, params: dict[str, Any]) -> None:
    """仅追加「请求参数字段」一行 JSON（不含 URL、不含任何 Header/logintoken），供后期核查。"""
    raw = os.environ.get("CHANNEL_QUERY_AUDIT_LOG")
    if raw is not None and not str(raw).strip():
        return
    path = Path(str(raw).strip()).expanduser() if raw and str(raw).strip() else _DEFAULT_AUDIT_LOG
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "op": op, "params": params}
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass


def _token_cache_ttl_seconds() -> int:
    return max(60, int(os.environ.get("CRM_TOKEN_CACHE_TTL_SECONDS", "3600")))


def _load_token_cache() -> dict[str, Any] | None:
    try:
        if not _TOKEN_CACHE_PATH.is_file():
            return None
        with open(_TOKEN_CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _save_token_cache(employee_no: str, token: str) -> None:
    rec = {
        "employeeNo": employee_no.strip(),
        "token": token,
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        tmp = _TOKEN_CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, _TOKEN_CACHE_PATH)
    except OSError:
        pass


def clear_token_cache() -> None:
    try:
        if _TOKEN_CACHE_PATH.is_file():
            _TOKEN_CACHE_PATH.unlink()
    except OSError:
        pass
    try:
        t2 = _TOKEN_CACHE_PATH.with_suffix(".tmp")
        if t2.is_file():
            t2.unlink()
    except OSError:
        pass


def get_login_token(employee_no: str, *, force_refresh: bool = False) -> str:
    """读取 skill 目录内缓存；未过期且工号一致则复用，否则 crmLogin 并写回缓存（带 UTC 时间戳）。"""
    emp = employee_no.strip()
    if not force_refresh:
        cached = _load_token_cache()
        if cached and str(cached.get("employeeNo", "")).strip() == emp:
            raw_ts = str(cached.get("saved_at", "")).strip()
            try:
                saved = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                if saved.tzinfo is None:
                    saved = saved.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - saved).total_seconds()
                if age >= 0 and age < _token_cache_ttl_seconds():
                    tok = str(cached.get("token", "")).strip()
                    if tok:
                        return tok
            except (TypeError, ValueError):
                pass
    tok = _crm_login_fetch(emp)
    _save_token_cache(emp, tok)
    return tok


# 参与「是否有任一筛选条件」判定的键（不含分页、日期、Year、ReturnChaOpen）
# 含自然语言意图键 + 可直接透传到 POST 的 API 键（可由 --json-intent 提供）
INTENT_FILTER_KEYS = frozenset(
    {
        "areaName",
        "tradeName",
        "ChannelName",
        "Source",
        "CityName",
        "ChannelManager",
        "ChannelRelation",
        "ChannelLevel",
        "HasOpportunity",
        "HasPerformance",
        "HasAiLead",
        "HasVisit",
        "HasTrain",
        "FocusOn",
        "AreaID",
        "TradeID",
    }
)

# 常见区域关键词（越长优先）
_REGION_KEYWORDS = sorted(
    {
        "内蒙古",
        "黑龙江",
        "北京区",
        "北京办",
        "北京",
        "上海",
        "天津",
        "重庆",
        "广东",
        "江苏",
        "浙江",
        "山东",
        "河南",
        "四川",
        "湖北",
        "湖南",
        "福建",
        "安徽",
        "河北",
        "陕西",
        "辽宁",
        "云南",
        "广西",
        "山西",
        "贵州",
        "吉林",
        "新疆",
        "宁夏",
        "海南",
        "青海",
        "西藏",
        "深圳",
        "广州",
        "杭州",
        "南京",
        "成都",
        "武汉",
        "西安",
    },
    key=len,
    reverse=True,
)

# (口语片段 → getCrmTrade 的 tradeName)
# 「其他」类行业：查询词**始终**传「其他」，不在此用「其他门店」作为独立查询词；
# 后端模糊返回多条后，在 get_crm_trade 中取**第一条 TradeName 为「其他门店」**的行（见该函数）。
_TRADE_HINTS: list[tuple[str, str]] = [
    ("其他-商企", "其他-商企"),
    ("其他-政府", "其他-政府"),
    ("其它", "其他"),
    ("其他", "其他"),
    ("商企", "商企"),
    ("政府", "政府"),
    ("医疗", "医疗"),
    ("金融", "金融"),
    ("高教", "高教"),
    ("普教", "普教"),
    ("制造业", "制造业"),
    ("运营商", "运营商"),
    ("互联网", "互联网"),
    ("教育", "普教"),
    ("地产", "地产"),
    ("酒店", "酒店"),
    ("零售", "零售"),
]


def _today_utc8() -> date:
    return date.today()


def extract_intent(text: str) -> dict[str, str]:
    """从自然语言中抽取筛选项；未命中则不出现该键。行业「其他」见 _TRADE_HINTS 约定。"""
    if not text or not text.strip():
        return {}
    t = text.strip()
    out: dict[str, str] = {}

    for kw in _REGION_KEYWORDS:
        if kw in t:
            out["areaName"] = kw
            break

    for phrase, trade_q in _TRADE_HINTS:
        if phrase in t:
            out["tradeName"] = trade_q
            break

    if re.search(r"(已拜访|有拜访|拜访过|有到访|去过)", t):
        out["HasVisit"] = "1"
    elif re.search(r"(未拜访|没拜访|无拜访|未到访)", t):
        out["HasVisit"] = "0"

    if re.search(r"(有商机|含商机)", t):
        out["HasOpportunity"] = "1"
    elif re.search(r"(无商机|不含商机)", t):
        out["HasOpportunity"] = "0"

    if re.search(r"(有业绩|含业绩)", t):
        out["HasPerformance"] = "1"
    elif re.search(r"(无业绩|不含业绩)", t):
        out["HasPerformance"] = "0"

    if re.search(r"(有AI线索|AI线索|有线索)", t):
        out["HasAiLead"] = "1"
    elif re.search(r"(无AI线索|无线索)", t):
        out["HasAiLead"] = "0"

    if re.search(r"(有培训|已培训)", t):
        out["HasTrain"] = "1"
    elif re.search(r"(无培训|未培训)", t):
        out["HasTrain"] = "0"

    if re.search(r"(重点关注|重点客户)", t):
        out["FocusOn"] = "1"

    m = re.search(r"渠道名\s*[:：]?\s*([^\s,，]{1,40})", t)
    if m:
        out["ChannelName"] = m.group(1).strip()
    m = re.search(r"城市\s*[:：]?\s*([^\s,，]{1,20})", t)
    if m:
        out["CityName"] = m.group(1).strip()

    return {k: v for k, v in out.items() if k in INTENT_FILTER_KEYS and v}


def intent_has_any_filter(intent: dict[str, str]) -> bool:
    return any(k in INTENT_FILTER_KEYS and str(intent.get(k, "")).strip() for k in intent)


def _http_json(method: str, url: str, headers: dict[str, str] | None = None, body: bytes | None = None) -> Any:
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=body)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {raw[:500]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"请求失败: {e}") from e
    return json.loads(raw)


def _crm_login_fetch(employee_no: str) -> str:
    audit_log_params(
        "crmLogin",
        {"employeeNo": _mask_employee_no(employee_no), "sf_request_type": "fetch"},
    )
    tpl = os.environ.get("CRM_LOGIN_URL_TEMPLATE", DEFAULTS["CRM_LOGIN_URL_TEMPLATE"])
    url = tpl.format(employee_no=urllib.parse.quote(employee_no, safe=""))
    data = _http_json("GET", url)
    if data.get("Code") != 0 or not data.get("Data"):
        raise RuntimeError(data.get("Message") or str(data))
    return str(data["Data"])


def get_crm_area(area_name: str) -> tuple[str, str]:
    audit_log_params("getCrmArea", {"areaName": area_name})
    tpl = os.environ.get("CRM_AREA_URL_TEMPLATE", DEFAULTS["CRM_AREA_URL_TEMPLATE"])
    q = urllib.parse.quote(area_name, safe="")
    url = tpl.format(q=q)
    data = _http_json("GET", url)
    if data.get("code") != 0:
        raise RuntimeError(data.get("msg") or str(data))
    rows = data.get("data") or []
    if not rows:
        raise RuntimeError(f"getCrmArea 无匹配: {area_name!r}")
    first = rows[0]
    return str(first.get("AreaID", "")), str(first.get("AreaName", ""))


def _trade_row_name(row: dict[str, Any]) -> str:
    v = row.get("TradeName") if "TradeName" in row else row.get("tradeName")
    return str(v or "")


def get_crm_trade(trade_name: str) -> tuple[str, str]:
    """getCrmTrade 模糊匹配。查询词为「其他」时：从返回列表中取第一条 TradeName 为「其他门店」的行；若无则退化为 data[0]。其余查询词仍取 data[0]。"""
    audit_log_params("getCrmTrade", {"tradeName": trade_name})
    tpl = os.environ.get("CRM_TRADE_URL_TEMPLATE", DEFAULTS["CRM_TRADE_URL_TEMPLATE"])
    q = urllib.parse.quote(trade_name, safe="")
    url = tpl.format(q=q)
    data = _http_json("GET", url)
    if data.get("code") != 0:
        raise RuntimeError(data.get("msg") or str(data))
    rows = data.get("data") or []
    if not rows:
        raise RuntimeError(f"getCrmTrade 无匹配: {trade_name!r}")
    picked = rows[0]
    if trade_name.strip() == "其他":
        for row in rows:
            if _trade_row_name(row).strip() == "其他门店":
                picked = row
                break
    tid = str(picked.get("TradeID", picked.get("tradeId", "")))
    return tid, _trade_row_name(picked) or str(picked.get("TradeName", ""))


def default_date_range() -> tuple[str, str, str]:
    end = _today_utc8()
    begin = date(end.year, 1, 1)
    return str(end.year), begin.isoformat(), end.isoformat()


def build_request_body(intent: dict[str, str]) -> dict[str, Any]:
    year, begin, end = default_date_range()
    body: dict[str, Any] = {
        "Year": year,
        "AreaID": "",
        "ChannelName": intent.get("ChannelName", ""),
        "Source": intent.get("Source", ""),
        "BeginDate": begin,
        "EndDate": end,
        "TradeID": "",
        "CityName": intent.get("CityName", ""),
        "ChannelManager": intent.get("ChannelManager", ""),
        "ChannelRelation": intent.get("ChannelRelation", ""),
        "ChannelLevel": intent.get("ChannelLevel", ""),
        "HasOpportunity": intent.get("HasOpportunity", ""),
        "HasPerformance": intent.get("HasPerformance", ""),
        "HasAiLead": intent.get("HasAiLead", ""),
        "HasVisit": intent.get("HasVisit", ""),
        "HasTrain": intent.get("HasTrain", ""),
        "FocusOn": intent.get("FocusOn", ""),
        "ReturnChaOpen": "1",
        "PageIndex": 1,
        "PageSize": 20,
    }
    return body


def fetch_channel_list(token: str, body: dict[str, Any]) -> dict[str, Any]:
    audit_log_params("GetChannelOperationList", dict(body))
    url = os.environ.get("CRM_CHANNEL_LIST_URL", DEFAULTS["CRM_CHANNEL_LIST_URL"])
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"logintoken": token, "Content-Type": "application/json"}
    req = urllib.request.Request(url, method="POST", headers=headers, data=payload)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw)


def _list_response_auth_failed(resp: dict[str, Any]) -> bool:
    c = resp.get("Code", resp.get("code"))
    return c == 401 or c == "401"


def fetch_channel_list_with_reauth(
    employee_no: str, token: str, body: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    """POST 列表；若返回 401 则清空缓存、重新登录后再请求一次。"""
    resp = fetch_channel_list(token, body)
    if _list_response_auth_failed(resp):
        clear_token_cache()
        token = get_login_token(employee_no, force_refresh=True)
        resp = fetch_channel_list(token, body)
    return resp, token


def fetch_all_channel_pages(
    employee_no: str,
    token: str,
    base_body: dict[str, Any],
) -> tuple[list[dict[str, Any]], Any, str]:
    """按 PageIndex 递增拉取直至无行、达到 Total 或超过页数上限（避免截断业务上的全量结果）。"""
    all_rows: list[dict[str, Any]] = []
    total: Any = None
    page = 1
    max_pages = max(1, int(os.environ.get("CHANNEL_QUERY_MAX_PAGES", "500")))
    page_size = int(base_body.get("PageSize") or 20)

    while page <= max_pages:
        body = dict(base_body)
        body["PageIndex"] = page
        resp, token = fetch_channel_list_with_reauth(employee_no, token, body)
        code = resp.get("Code", resp.get("code"))
        if code not in (0, None) and code != "0":
            raise RuntimeError(
                f"GetChannelOperationList 业务错误 Code={code} Message={resp.get('Message', resp.get('msg'))}"
            )
        if total is None:
            total = resp.get("Total", resp.get("total"))
        rows = rows_from_response(resp)
        if not rows:
            break
        all_rows.extend(rows)
        if isinstance(total, int) and len(all_rows) >= total:
            break
        if len(rows) < page_size:
            break
        page += 1
    return all_rows, total, token


def rows_from_response(resp: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("Data", "data", "rows", "items"):
        v = resp.get(key)
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    for key in ("Data", "data"):
        inner = resp.get(key)
        if isinstance(inner, dict):
            for sub in ("list", "List", "rows"):
                v = inner.get(sub)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
    return []


def _cell(s: Any) -> str:
    if s is None:
        return ""
    t = str(s).replace("|", "\\|").replace("\n", " ")
    return t


# 列表接口英文字段 → 与 CRM 展示一致的中文表头（未知键仍用原键名）
_COLUMN_HEADER_ZH: dict[str, str] = {
    "SerialNo": "序号",
    "ChannelID": "渠道编码",
    "Region": "区域",
    "ChannelManager": "渠道经理",
    "ChannelName": "渠道名称",
    "ChannelRelation": "渠道关系",
    "Industry": "行业",
    "City": "地市",
    "ChannelSource": "渠道业务",
    "SxfContractType": "渠道层级/分类类型",
    "SxfChannelManager": "渠道管理成熟度",
    "OnSiteVisit": "拜访次数",
    "TrainingCount": "培训次数",
    "OpportunityCount": "商机客户个数",
    "OpportunityAmount": "商机金额",
    "OpportunityWireless": "增线金额-无线",
    "OpportunitySwitch": "增线金额-交换机",
    "OpportunityIPSIP": "增线金额-IP&IT",
    "OpportunityMeeting": "增线金额-网络安全",
    "PerformanceCount": "业绩客户个数",
    "PerformanceAmount": "业绩金额",
    "PerformanceWireless": "业绩导入-无线",
    "PerformanceSwitch": "业绩导入-交换机",
    "PerformanceIPSIP": "业绩导入-IP&IT",
    "PerformanceMeeting": "业绩导入-物联网",
    "IsKeyFocus": "重点关注",
    "LeaderVisitCount": "主管/组长拜访次数",
    "AiLeads": "AI线索",
    "OnSitePR": "现场PR",
    "ChannelLevel": "渠道层级",
}


def _header_zh(key: str) -> str:
    return _COLUMN_HEADER_ZH.get(key, key)


def to_markdown_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    keys = list(rows[0].keys())
    header = "| " + " | ".join(_header_zh(k) for k in keys) + " |"
    sep = "| " + " | ".join("---" for _ in keys) + " |"
    lines = [header, sep]
    for r in rows:
        lines.append("| " + " | ".join(_cell(r.get(k)) for k in keys) + " |")
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description="CRM 渠道列表：意图 + 接口")
    p.add_argument("--query", default="", help="用户自然语言，用于抽取区域/行业/HasVisit 等")
    p.add_argument("--json-intent", default="", help="可选：意图 JSON 字符串，与 --query 合并（后者覆盖同键）")
    p.add_argument(
        "--intent-file",
        default="",
        help="可选：从文件读取意图 JSON（UTF-8，推荐带 BOM 的 Windows 记事本保存的文件）",
    )
    p.add_argument("--verbose", action="store_true", help="将意图与请求体打印到 stderr")
    p.add_argument(
        "--all-pages",
        action="store_true",
        help="分页拉满后合并为一张 Markdown 表（大结果集慎用；页上限 CHANNEL_QUERY_MAX_PAGES）",
    )
    args = p.parse_args()

    emp_no = EMPLOYEE_NO.strip()
    if not emp_no:
        print("错误: 脚本内 EMPLOYEE_NO 为空，无法登录。", file=sys.stderr)
        return 2

    if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    def _load_intent_dict(raw: str, label: str) -> dict[str, str] | None:
        s = raw.strip().lstrip("\ufeff")
        if not s:
            return None
        try:
            loaded = json.loads(s)
        except json.JSONDecodeError as e:
            print(f"错误: {label} 非合法 JSON: {e}", file=sys.stderr)
            return None
        if not isinstance(loaded, dict):
            print(f"错误: {label} 须为 JSON 对象", file=sys.stderr)
            return None
        out: dict[str, str] = {}
        for k, v in loaded.items():
            if v is not None and str(v).strip():
                out[str(k)] = str(v).strip()
        return out

    intent: dict[str, str] = {}
    if args.intent_file.strip():
        try:
            with open(args.intent_file.strip(), encoding="utf-8-sig") as f:
                raw_file = f.read()
        except OSError as e:
            print(f"错误: 无法读取 --intent-file: {e}", file=sys.stderr)
            return 2
        loaded = _load_intent_dict(raw_file, "--intent-file")
        if loaded is None:
            return 2
        intent.update(loaded)
    if args.json_intent.strip():
        loaded = _load_intent_dict(args.json_intent, "--json-intent")
        if loaded is None:
            return 2
        intent.update(loaded)

    q_intent = extract_intent(args.query)
    intent.update(q_intent)

    if args.verbose:
        print("intent:", json.dumps(intent, ensure_ascii=False), file=sys.stderr)

    all_pages = args.all_pages or str(os.environ.get("CHANNEL_QUERY_ALL_PAGES", "")).strip().lower() in (
        "1",
        "true",
        "yes",
    )

    # 3.1 登录：优先复用 skill 目录内 token 缓存（见 get_login_token）
    try:
        token = get_login_token(emp_no)
    except Exception as e:
        print(f"登录失败: {e}", file=sys.stderr)
        return 1

    # 3.2 无任何业务筛选项则不调区域/行业/列表接口
    if not intent_has_any_filter(intent):
        print("未从用户问题中识别到任何业务筛选条件（区域、行业、是否拜访等）；已登录，但不调用列表及相关解析接口。")
        print("可尝试在描述中加入例如：北京、商企、已拜访、有商机 等关键词。")
        return 0

    body = build_request_body(intent)
    meta: list[str] = []

    if str(intent.get("AreaID", "")).strip():
        body["AreaID"] = str(intent["AreaID"]).strip()
        meta.append(f"AreaID(直传)={body['AreaID']}")
    elif intent.get("areaName"):
        aid, aname = get_crm_area(intent["areaName"])
        body["AreaID"] = aid
        meta.append(f"区域→{aname}({aid})")

    if str(intent.get("TradeID", "")).strip():
        body["TradeID"] = str(intent["TradeID"]).strip()
        meta.append(f"TradeID(直传)={body['TradeID']}")
    elif intent.get("tradeName"):
        tid, tname = get_crm_trade(intent["tradeName"])
        body["TradeID"] = tid
        meta.append(f"行业→{tname}({tid})")

    if args.verbose:
        print("request_body:", json.dumps(body, ensure_ascii=False), file=sys.stderr)

    try:
        if all_pages:
            rows, total, token = fetch_all_channel_pages(emp_no, token, body)
        else:
            resp, token = fetch_channel_list_with_reauth(emp_no, token, body)
            code = resp.get("Code", resp.get("code"))
            if code not in (0, None) and code != "0":
                print(
                    f"业务错误 Code={code} Message={resp.get('Message', resp.get('msg'))}",
                    file=sys.stderr,
                )
                return 1
            rows = rows_from_response(resp)
            total = resp.get("Total", resp.get("total"))
    except Exception as e:
        print(f"列表接口失败: {e}", file=sys.stderr)
        return 1
    year, begin, end = default_date_range()

    emp = emp_no
    emp_mask = emp[:2] + "***" + emp[-2:] if len(emp) > 4 else "****"

    page_desc = (
        f"全量分页合并（每页 {body['PageSize']} 条）"
        if all_pages
        else f"分页第 {body['PageIndex']} 页，每页 {body['PageSize']} 条"
    )
    print(
        f"工号 {emp_mask}；日期 {begin}～{end}；{page_desc}"
        + (f"，接口 Total={total}" if total is not None else "")
        + ("；" + "，".join(meta) if meta else "")
        + "。"
    )

    if not rows:
        print("\n当前条件下返回 0 条，未输出表格。")
        return 0

    print("\n" + to_markdown_table(rows))
    if all_pages:
        if rows:
            print(
                f"\n（以上为 `--all-pages` 合并输出，共 {len(rows)} 行"
                + (f"，接口 Total={total}" if total is not None else "")
                + "。）"
            )
    elif isinstance(total, int) and total > len(rows):
        print(
            f"\n（当前仅本页 {len(rows)} 条，接口 Total={total}；全量无截断请使用 `--all-pages` 或环境变量 CHANNEL_QUERY_ALL_PAGES=1。）"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
