# 案例助手 Agent API 契约

## CaseAgentSqlSearchRequest（POST `/cases/agent/sql-search`，**主检索**）

```typescript
interface CaseAgentSqlSearchRequest {
  user_text: string
  reasoning: string
  province_core?: string | null
  city_like?: string | null
  industry_like?: string | null
  industry_major_in?: string[]       // 教育 → ['普教','高教']
  product_filter?: string | null
  solution_like?: string | null
  requirements_like?: string | null
  device_min?: number | null
  device_max?: number | null
  scale_bucket?: string | null
  prestige_l2?: string | null
  prestige_domain?: string | null
  customer_like?: string | null
  keyword?: string | null          // 不含 industry 列；教育类通常留空
  type: 'standard' | 'nonstandard'
  sort: '综合排序' | '按照规模排序'
  page: number
  page_size: number
}
```

对齐 `dw_api/sql/case_query_ai_search.sql` 参数区；**禁止**提交原始 SQL 字符串。

### 填槽规则

- **教育** / 教育行业 / 教育案例 → `industry_major_in: ['普教','高教']`，勿 `keyword: '教育'`
- **产品词**（核心交换机）→ `product_filter` 或 `solution_like`
- **985** → `prestige_l2: '985'`, `prestige_domain: '教育'`

## CaseSearchRequest（POST `/cases/agent/search`，筛选面板等价，非 AI 主路径）

```typescript
interface CaseSearchRequest {
  query: string
  query_active: boolean
  type: 'standard' | 'nonstandard'
  filters: {
    provinces: string[]
    cities: string[]
    industry: string[]
    product: string[]
    scale: string[]
    scale_min: number | null
    scale_max: number | null
    customer_name: string
  }
  sort: '综合排序' | '按照规模排序'
  page: number
  page_size: number
  sort_reference?: { lat: number; lng: number }  // 一般不用
}
```

### query_active 语义

- `true`：`query` 经 `normalize_query` 后参与全文 `ILIKE`（去「公司」「案例」「有哪些」等口语词）
- `false`：**不使用** `query` 检索，仅 `filters` 生效

### scale 档位与 SQL

| `filters.scale` | device_count |
|-----------------|--------------|
| 100个以下 | < 100 |
| 100-500个 | 100–500 |
| 500-1000个 | 501–1000 |
| 1000个以上 | > 1000 |

`scale_min` / `scale_max` 与档位可同时存在时，后端 AND 条件。

## CaseSearchResponse

```typescript
interface CaseSearchResponse {
  items: CaseItem[]
  total: number
  page: number
  page_size: number
  page_count: number
  meta: { typeLabel: string; actionText: string; resultMeta: string }
}
```

## CaseItem（可展示白名单）

| 字段 | 说明 |
|------|------|
| `id` | 列表/详情主键；非标准案例为 `1000000 + 库 id` |
| `name` | 客户名 |
| `type` | standard / nonstandard |
| `province`, `city`, `region` | 地域 |
| `industry`, `product` | 行业、产品展示串 |
| `scale_number`, `scale`, `scale_display` | 设备规模 |
| `fame`, `tags` | 知名度标签 |
| `summary` | 列表摘要（多为 project_scene） |
| `project_background` | 详情：客户简介 |
| `requirements`, `solution`, `value` | 详情：需求 / 方案 / 效果 |
| `project_time` | 案例建设时间 |
| `sales_owner` | 销售人（内部字段，对外答复慎提全员工号） |
| `image_ready` | 是否有 PDF 附件 |
| `source`, `updated_at` | 来源合集、更新时间 |
| `product_affiliation` | `[{ major, minor }]` |

## 禁止查询 / 禁止输出

| 禁止项 | 说明 |
|--------|------|
| `total_amount`、成交金额、合同额 | API 未暴露；不得推测 |
| `registered_company_credit_code` | 信用代码 |
| 完整 `raw_json`、CRM 订单明细 | 含金额、型号台数原始响应 |
| `case_attachments` 文件内容 | 用 `image_ready` + 附件接口，勿 dump 二进制 |
| 按金额排序 / 聚合统计 | 接口不支持 |

用户问「销售额 TOP10」「金额最大」→ 明确拒绝并给替代方案（按 `scale`、按行业列举）。

## TaxonomyFiltersResponse

`GET /sf/api/cases/taxonomy/filters`

- `areas`: `{ "安徽省": ["合肥市", ...], ... }`
- `industries`: 树形 `{ label, children }`
- `products`: 产品树
- `scale_options`: 四个规模档位字符串

**纪律**：`filters` 中的省/市/产品名应尽量与 taxonomy 一致；口语标签走 [oral-mappings.json](oral-mappings.json)。

## 口语映射（标签类查询）

面板筛选项 **没有** 的语义（央国企、985、访客认证、华东…）→ 读 `oral-mappings.json`，按 `search_plan` 执行。  
API 将来可增加 `filters.prestige`；当前用 **多路 query + post_filter(fame/tags)** 逼近标签语义。

| 维护项 | 文件 |
|--------|------|
| 映射数据 | `oral-mappings.json` |
| 沉淀流程 | `ORAL_MAPPINGS.md` |
| 解析脚本 | `scripts/resolve_oral_query.py` |

## Agent schema

`GET /sf/api/cases/agent/schema` 返回 SQL 填槽字段说明、`sort`、`type` 枚举及填槽规则。

主检索：`POST /sf/api/cases/agent/sql-search`
