# 口语化映射 · 维护手册

AI 问话查询的核心价值：**用户说的是标签/场景/口语，筛选项里没有的也要能查**。  
本文件与 [`oral-mappings.json`](oral-mappings.json) 配合使用；**映射表是动态资产，可持续沉淀**。

## 1. 工作流（Agent 必遵）

```
用户原话
  → 读 oral-mappings.json，最长匹配 oral 短语
  → 命中：按 search_plan 组装 1..N 个 API 请求，合并结果，应用 post_filter
  → 未命中：解析剩余语义 → 组装请求 → 【沉淀流程】
  → 输出回答 + search_audit（含 mapping_id）
```

**不设「标签类问题不能做」的边界**；只设 **保密纪律**（金额、信用代码等仍禁止）。

## 2. 映射条目结构

| 字段 | 含义 |
|------|------|
| `id` | 稳定键，如 `prestige_central_soe`；沉淀后不要改 |
| `oral[]` | 触发口语列表，**任一子串命中**即选用该条（长词优先） |
| `category` | `prestige` / `industry` / `product` / `scene` / `region` / `compound` |
| `targets` | 语义目标（给人看 + 给 post_filter 用） |
| `search_plan` | 可执行的检索计划（见下） |
| `status` | `active` / `draft` / `deprecated` |

### search_plan.strategy

| strategy | 行为 |
|----------|------|
| `single_query` | 一个 `CaseSearchRequest` |
| `multi_query_union` | 多个请求，按 `id` 去重合并 |
| `filter_only` | `query_active: false`，只靠 filters |

### post_filter（API 无对应筛选项时的标签逼近）

在合并后的 `items` 上过滤：

- `fame_or_tags_match_any`：检查 `fame` 与 `tags` 是否 **包含** 任一子串
- `industry_match_any`：检查 `industry` 是否包含
- `fame_match_mode`：目前仅 `contains`

后端将来提供 `filters.prestige` 后，可在同一条目增加 `future_api` 字段，逐步切换。

## 3. 口语归一化（query_normalize）

与后端 `normalize_query` **叠加**使用：

1. 去掉 `query_normalize.strip_phrases` 中的口语壳（「有哪些」「案例」…）
2. 去掉 `strip_chars`、`strip_suffixes`
3. 若整句已命中 `oral[]` 映射，**以 search_plan 为准**，不必再拆词

维护时：新的高频口语壳 → 追加到 `query_normalize.strip_phrases`，**不要**写进业务映射。

## 4. 沉淀流程（预设之外的新口语）

当用户说法 **未命中** 任何 `oral[]`：

1. **先查后写**：仍按最佳理解发起检索，给用户初步结果
2. **提议映射**：用自然语言说明拟沉淀内容，例如：
   > 您说的「专精特新」我理解为知名度标签。拟新增映射 `prestige_zhuanjingtexin`，oral: ["专精特新"], post_filter 匹配 fame/tags 含「专精特新」。是否写入映射表？
3. **用户确认后** 追加到 `oral-mappings.json`：
   - `status: "draft"` → 验证 1～2 次后改 `active`
   - 填写 `added_at`、`evidence`（用户原话或样例 case id）
   - 更新顶层 `updated_at`
4. **冲突处理**：新 oral 与已有条目重叠 → 合并 `oral[]` 到已有 `id`，不新建重复 id

Agent **不得**未经用户同意批量写入；**可以**在用户明确说「记下来」「以后都这么查」时写入。

## 5. 预设映射一览（摘要）

| oral 示例 | id | 语义 |
|-----------|-----|------|
| 央国企、央企国企 | `prestige_central_soe` | 央企 ∪ 国企（知名度） |
| 国企、国有企业 | `prestige_soe_only` | 国企 |
| 央企、中央企业 | `prestige_central_enterprise` | 央企 |
| 世界500强、500强 | `prestige_fortune_500` | 世界500强 |
| 上市公司 | `prestige_listed` | 上市 |
| 三甲、三甲医院 | `prestige_top_hospital` | 三甲（偏医疗） |
| 985高校 | `prestige_985` | 高教 + 985 |
| 无线校园 | `scene_wireless_campus` | 场景 |
| 访客认证 | `scene_guest_wifi` | 场景 |
| 华东、长三角 | `region_east_china` | 多省 filters（地理省） |
| 华北、东北、西北、总部 | `office_region_*` | `filters.office_regions`（办事处归属，对齐 `sales_cases.region`） |

完整定义以 JSON 为准。

**办事处区 vs 地理省**：用户说「华北案例」指办事处 **华北**（`region=华北`），不是京津冀晋蒙五省合集；后者条数更多且与案例归属不一致。

## 6. 与标准筛选项的关系

| 来源 | 用法 |
|------|------|
| 面板筛选项（省/行业/产品/规模） | 直接 `filters.*`，**不必**进 oral-mappings |
| 标签/口碑/场景/缩写（央国企、985、访客认证） | **必须**走 oral-mappings |
| 客户全名 | `filters.customer_name` 或映射 `category: compound` |

用户一句话里 **可同时命中映射 + 筛选项**：映射给出标签检索计划，省/行业等追加到每个 query 的 `filters`。

## 7. 命令行验证

```bash
# 解析口语，打印将执行的请求计划（不发 HTTP）
python scripts/resolve_oral_query.py "央国企的案例有哪些" --explain

# 解析并实际检索
python scripts/resolve_oral_query.py "央国企的案例有哪些" --base http://127.0.0.1:8001
```
