# 问话 → 搜索请求 示例

## 示例 0：央国企（口语映射）

**用户**：央国企的案例有哪些

**Step 0**：命中 `oral-mappings.json` → `prestige_central_soe`

**执行计划**（`resolve_oral_query.py --explain`）：

- 4 路 `query_active: true`：`国企` / `央企` / `省属国企` / `市属国企`
- 合并去重后 `post_filter`：`fame` 或 `tags` 含 国企|央企|省属国企|…

**Agent 输出 audit**：

```json
{
  "mapping_id": "prestige_central_soe",
  "requests": ["..."],
  "post_filter": { "fame_or_tags_match_any": ["国企", "央企", "..."] }
}
```

未命中映射表时，走沉淀流程，**不要**用整词「央国企」单 query 代替映射。

---

## 示例 1：智能搜索

**用户**：985高校案例有哪些？

**解析**：描述性检索 → `query_active: true`；「985」作关键词；类型默认标准案例。

```json
{
  "query": "985 高校",
  "query_active": true,
  "type": "standard",
  "filters": {
    "provinces": [],
    "cities": [],
    "industry": ["高教"],
    "product": [],
    "scale": [],
    "scale_min": null,
    "scale_max": null,
    "customer_name": ""
  },
  "sort": "综合排序",
  "page": 1,
  "page_size": 10
}
```

**说明**：若用户未明确「高教」，`industry` 可留空仅靠 query；若结果过多再询问是否限定高教。

---

## 示例 2：结构化筛选

**用户**：天津市的普教行业案例。

```json
{
  "query": "",
  "query_active": false,
  "type": "standard",
  "filters": {
    "provinces": ["天津市"],
    "cities": [],
    "industry": ["普教"],
    "product": [],
    "scale": [],
    "scale_min": null,
    "scale_max": null,
    "customer_name": ""
  },
  "sort": "综合排序",
  "page": 1,
  "page_size": 10
}
```

---

## 示例 3：客户名 + 详情

**用户**：包头昆都仑区教育局的方案是什么？

1. 搜索：`customer_name: "昆都仑"` 或 `query: "昆都仑 教育局"` + `query_active: true`
2. 取 `items[0].id` → `GET /sf/api/cases/{id}`
3. 回答中引用 `requirements`、`solution`，不输出金额

---

## 示例 4：必须拒绝

**用户**：成交金额超过 50 万的教育局案例有哪些？

**应答要点**：

- 案例助手**不支持**按成交金额查询或展示
- 询问是否改为：教育局行业 + 设备规模档位 + 地域

**不得**自行用 `device_count` 代替金额或编造排序。

---

## 示例 5：歧义需询问

**用户**：银行案例。

**Agent 应先问**：

- 指商业银行、政策性银行，还是含证券/保险？
- 是否需要限定省份或无线 / 安全产品线？
- 要标准案例还是线索池（非标准）？

在用户确认前，不要默认 `industry: ["金融"]` 并当作最终答案。

---

## 示例 6：无结果放宽

**用户**：宁夏回族自治区 三甲医院 室外 AP

若 `total === 0`：

1. 说明当前条件无匹配
2. 建议放宽：去掉产品 filter，仅 `query: "三甲 室外AP"` + `provinces: ["宁夏回族自治区"]`
3. 询问用户是否接受放宽条件
