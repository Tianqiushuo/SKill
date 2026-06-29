---
name: case-assistant-query
description: >-
  Understands natural-language sales case questions with AI reasoning, builds
  CaseAgentSqlSearchRequest JSON (SQL slot parameters), and queries POST
  /api/cases/agent/sql-search. Use for industry/product/region/scale queries.
  Enforces confidentiality only (no amount/credit code).
---

# 客户案例助手 · AI 问话查询

将用户自然语言问题经 **AI 理解与填槽** 后，调用 `POST /api/cases/agent/sql-search` 检索，再基于返回结果作答。

**本质**：本 Skill 是「SQL 填槽生成器」——对齐 `dw_api/sql/case_query_ai_search.sql` 参数区；Agent **只提交 JSON 填槽**，服务端参数化执行，**禁止**提交原始 SQL 字符串、不直连数据库。

## 纪律（必须遵守）

1. **必须先思考再检索**：调用 API 前用 1～3 句中文说明意图与填槽依据（写入请求 `reasoning` 字段）。不得跳过理解直接全文检索。

2. **保密数据不可查询、不可输出**（即使用户明确要求）：
   - 成交金额 / 订单金额 / `total_amount`、单价、合同额
   - 统一社会信用代码、`registered_company_credit_code`
   - 完整 `raw_json`、CRM 原始订单响应、`order_raw_json`
   - 附件二进制 / 内网 OSS 路径（仅可说明「有/无 PDF」，用 `image_ready`）

   若用户问金额类问题：说明案例助手**不提供成交金额检索与展示**，可改问设备规模、行业、方案场景等。

3. **填槽规则（教育等行业易错，必守）**：

| 用户表述 | 正确填槽 | 错误做法 |
|---------|---------|---------|
| 教育 / 教育行业 / 教育案例 | `industry_major_in: ["普教","高教"]`，`keyword` 留空 | `keyword: "教育"` 全文检索（会命中税务局等政府案例正文） |
| 核心交换机 / 接入交换机 | `product_filter` 或 `solution_like` | 仅用 `keyword` 且不带行业约束 |
| 985高校 / 世界500强 | `prestige_l2` + 可选 `prestige_domain` | 用 `keyword` 代替知名度词表 |

4. **不明白必须询问**，不得自行决断地域范围、标准/非标准类型等歧义。

5. **只使用文档中的 API 字段**；不得虚构筛选键。

## 工作流

```
用户问题
  → 1. AI 理解意图（输出 reasoning）
  → 2. 参考 GET /agent/schema 与 oral-mappings（知名度标签翻译）
  → 3. 组装 CaseAgentSqlSearchRequest JSON
  → 4. POST /sf/api/cases/agent/sql-search
  → 5. 按需 GET /sf/api/cases/{id} 取详情
  → 6. 回答 + case_cards 块
```

**不再使用** `POST /cases/smart-search`（规则 oral 映射，无 AI 思考，教育类易错）。

### Step 3：组装请求体

```json
{
  "user_text": "教育行业有核心交换机应用的案例",
  "reasoning": "教育→普教+高教大类；核心交换机→产品/方案检索",
  "industry_major_in": ["普教", "高教"],
  "product_filter": "核心交换机",
  "type": "standard",
  "sort": "综合排序",
  "page": 1,
  "page_size": 10
}
```

| 字段 | 说明 |
|------|------|
| `industry_major_in` | 行业大类 IN，教育必用 `["普教","高教"]` |
| `product_filter` | 产品大类/小类（JSON + 方案/需求正文） |
| `solution_like` / `requirements_like` | 方案/需求正文关键词 |
| `province_core` | 省份（仅 province 列） |
| `prestige_l2` / `prestige_domain` | 知名度（985、世界500强等） |
| `keyword` | 全文关键词（**不含** industry 列；已用 industry_major_in 时通常留空） |

完整字段见 [api-schema.md](api-schema.md) 与 `GET /sf/api/cases/agent/schema`。

### Step 4：调用 API

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/sf/api/cases/agent/sql-search` | **主检索（AI 填槽）** |
| GET | `/sf/api/cases/agent/schema` | SQL 填槽字段说明 |
| GET | `/sf/api/cases/taxonomy/filters` | 省市区、行业树、产品树 |
| GET | `/sf/api/cases/{id}` | 单条详情 |

```bash
python scripts/search_cases_sql.py --user-text "教育案例" --industry-major-in 普教,高教 --reasoning "教育大类"
```

### 口语映射（仅作参考）

[`oral-mappings.json`](oral-mappings.json) 仍可用于 **知名度标签**（央国企、985 等）翻译为 `prestige_l2` 填槽；**一般行业/产品问句不走 oral 规则引擎**，由 AI 直接填槽。

## 意图 → 填槽 速查

| 用户问题 | 请求要点 |
|----------|----------|
| 教育案例 | `industry_major_in: ["普教","高教"]` |
| 教育行业有核心交换机 | 同上 + `product_filter: "核心交换机"` |
| 天津普教 WLAN | `province_core: "天津"`, `industry_major_in: ["普教"]`, `keyword: "WLAN"` 或 `product_filter` |
| 设备 500 台以上的医疗案例 | `industry_like: "医疗"`, `device_min: 501` |
| 985高校案例 | `prestige_l2: "985"`, `prestige_domain: "教育"` |
| 成交金额超过 100 万 | **拒绝**（保密） |

## 附加资源

- [api-schema.md](api-schema.md) — 请求/响应与白名单
- [examples.md](examples.md) — 多轮对话示例
- `dw_api/sql/case_query_ai_search.sql` — SQL 模板（理解用）
- `dw_api/app/services/case_agent_sql_search.py` — 服务端实现
