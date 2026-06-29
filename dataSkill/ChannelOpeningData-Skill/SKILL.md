---
name: channel-opening-data
description: 运营/CRM 渠道数据查询。logintoken 缓存在 scripts/.crm_token_cache.json（时间戳+TTL 内复用）。意图识别 → channel_query.py → **用户回复须含 stdout 完整 Markdown 表（禁止提炼代替、禁止缺行缺列）**；全量用 --all-pages。无业务筛选项时不调列表接口。
---

# 渠道开通/运营数据查询（Channel Opening Data）

接口 URL 与请求体字段见 `references/endpoints.md`；**基址与现网不一致时以用户或环境为准**。实现侧优先使用本目录下 **`scripts/channel_query.py`**（标准库 HTTP，无额外依赖）。

## 何时读取参考文件

- 完整 URL、POST 模板：读 `references/endpoints.md`。
- 意图规则扩展（区域词表、行业口语、`HasVisit` 等同义词）：改 `scripts/channel_query.py` 中 `extract_intent`。

## 输入收集

1. **`employeeNo`**（工号）：Agent 对话中未提供则询问，**不要猜测**。**脚本** `channel_query.py` 为防漏传/伪造，将登录工号**写死在源码常量 `EMPLOYEE_NO`**（当前测试值），**不提供**「命令行省略则默认工号」；**上线前**须改为配置、密钥托管或经审计的入参方式，并删除硬编码。
2. **用户原话 / `--query`**：用于意图识别；也可经用户同意后传 `--json-intent` 覆盖结构化字段。
3. **时间范围**：脚本默认**当年 1 月 1 日～今天**（`Year` / `BeginDate` / `EndDate`）；若用户口头指定日期，在组装 JSON 时覆盖（脚本可后续扩展）。
4. **分页**：默认 `PageIndex: 1`，`PageSize: 20`。若 `Total` 大于本页行数：**默认只输出第一页**，表格下会提示；**不得**用几条文字概括代替未展示的行。需要**接口全量、单表无截断**时，使用 **`--all-pages`** 或环境变量 **`CHANNEL_QUERY_ALL_PAGES=1`**（大结果集慎用；页数上限 **`CHANNEL_QUERY_MAX_PAGES`**，默认 500 页）。

---

## 1. 用户意图识别（收到询问后先做）

从用户问题中**提取或判断**是否包含下列 **API 筛选项**（命中任意一类即视为「有条件」；未出现则**不写入**该字段）：

| 类别 | 典型说法 / 映射说明 |
| --- | --- |
| 区域 | 地名、片区（如北京、上海、北京办）；映射到 `getCrmArea` 的 `areaName`，再得 `AreaID`。**仅销售区域维度，不因「北京」等词自动按地市收窄**；地市需用户显式给 `CityName` 等。 |
| 行业 | 如商企、政府、医疗；映射到 `getCrmTrade` 的 `tradeName`，再得 `TradeID`。用户说「其他」指行业时，接口查询词**仅为「其他」**（「其它」同义）；后端模糊返回多条时，脚本**取第一条 `TradeName` 为「其他门店」**的行，若无该名则退化为 `data[0]`。「其他-商企」「其他-政府」等仍整词查询。 |
| `HasVisit` | 已拜访/有拜访/未拜访等 → 脚本内映射为 `"1"` / `"0"`（与后端约定不一致时在脚本中改）。 |
| 其他布尔型筛选项 | `HasOpportunity`、`HasPerformance`、`HasAiLead`、`HasTrain`、`FocusOn` 等，见脚本内正则。 |
| 文本类 | `ChannelName`、`CityName`（可扩展 `Source`、`ChannelManager` 等）。 |

**判定「是否有筛选条件」**：仅统计**业务维度**（上表及 `references/endpoints.md` 中除 `Year`、`BeginDate`、`EndDate`、`PageIndex`、`PageSize`、`ReturnChaOpen` 外的可选筛段）。**若一个都没有**：不向用户伪造列表数据；**不调用** `getCrmArea` / `getCrmTrade` / `GetChannelOperationList`。使用脚本时仍会执行 **3.1 `crmLogin`**，仅在 **3.2** 判定无筛选项后跳过后续接口。

Agent 可自行做意图解析，也可**直接执行脚本**，由脚本内 `extract_intent` 统一抽取。

---

## 2. 组装「登录态 + 请求体」（所谓组装 token）

含义：**不是**把筛选条件拼进 token 字符串，而是：

1. 调用 `crmLogin` 取得 **`logintoken`**（见 `references/endpoints.md`）。
2. 按意图拼装 **`GetChannelOperationList` 的 JSON**：意图里**出现过的键**填入对应值；`AreaID` / `TradeID` 可由 `--json-intent` 直传，否则在意图含区域名/行业名时经 Step B 解析写入；**未出现的筛选项保持 `""`**。`ReturnChaOpen` 固定 `"1"`。

---

## 3. Python 脚本 `scripts/channel_query.py`

约定行为（与需求对齐）：

1. **3.1** 获取 **`logintoken`**：脚本优先读 **`scripts/.crm_token_cache.json`**（与 `channel_query.py` 同目录，属 Skill 内本地缓存）。若存在且 **`employeeNo` 一致**、**`saved_at` 未超过 TTL**，则**复用** `token` 字段，不再请求 `crmLogin`；否则 GET `crmLogin` 并**写回**缓存（含 UTC **`saved_at`**）。TTL 秒数由环境变量 **`CRM_TOKEN_CACHE_TTL_SECONDS`** 控制（默认 3600）。列表接口若返回 **401**，脚本会**清空缓存**并重新登录后再请求一次。
2. **3.2** 若合并后的意图里**不存在任一业务筛选条件**：打印说明并结束（**不**调用 `getCrmArea`、`getCrmTrade`、`GetChannelOperationList`）。
3. **3.3** 若**至少有一个**业务筛选条件：按需调用 `getCrmArea` / `getCrmTrade`（有意图中的区域名/行业名且未直传 `AreaID`/`TradeID` 时），再 **POST** `GetChannelOperationList`，解析 `Data` 等列表字段。

**调用示例**（在用户机器、网络可达 CRM 与内网时）：

```bash
# 工号仅来自脚本内 EMPLOYEE_NO 常量，不传参、不设 CLI 默认
python scripts/channel_query.py --query "北京 商企 已拜访"
# 合并全部分页，输出一张完整 Markdown 表（数据量大时慎用）
python scripts/channel_query.py --query "北京" --all-pages
```

可选：`--json-intent` 传入 JSON 对象字符串；Windows PowerShell 易误解析引号，可改用 **`--intent-file path/to/intent.json`**（UTF-8）。二者均先载入，再由 `extract_intent(--query)` **覆盖同名字段**；可直传 `AreaID` / `TradeID` 等，亦计入「是否有筛选条件」。

排障：`--verbose` 将意图与最终 body 打到 stderr。请求参数字段审计见上文 **「请求参数审计日志」**。

### Agent 呈现结果（与「提炼」区分，**强制**）

- 运行 `channel_query.py` 后，**标准输出中 Markdown 表格整块**（以表头行含 `|`、紧随 `| --- |` 分隔行、直至**最后一行数据**）为**主交付物**，须**原样、完整**复制到对用户的回复中。
- **禁止**：用 bullet、编号列表、一段话「提炼渠道要点」等**替代**表格；**禁止**省略列、合并行、截断单元格；**禁止**只贴「前 N 条示例」而省略其余数据行——若默认只跑第一页且用户要全量，应**改用 `--all-pages` 重跑**后再贴全表。
- 允许在表格**前/后**各加**少量**说明（工号脱敏、条件、日期、`Total`、是否全量分页）；**不得**用长文挤掉或包裹后不再保留可复制的 Markdown 表结构。
- 仅当脚本明确「0 条」且无表时，可不输出表。

---

## 4. Step A / B / C（与脚本等价的手动流水线）

### Step A — 登录

1. 脚本：`get_login_token` 先读 **`scripts/.crm_token_cache.json`**，未过期则复用；否则 GET `crmLogin`；**仅当** `Code === 0` 且 `Data` 非空 → 写入缓存并 `token = Data`。
2. 失败则中止，展示 `Message` / HTTP 错误。
3. 回复中**不要**贴完整 token。

### Step B — `AreaID` / `TradeID`（仅在意图包含区域/行业时）

1. GET `getCrmArea` / `getCrmTrade`，中文 query **UTF-8 URL 编码**。
2. 成功：`code === 0`；`data` 非空则取 **`data[0]`** 的 `AreaID` / `TradeID`。
3. `data` 为空：中止列表调用，请用户改关键词。

### Step C — 渠道运营列表

1. POST `GetChannelOperationList`；Header：`logintoken`、`Content-Type: application/json`。
2. Body 见 `references/endpoints.md`；**只填意图中出现的筛选项 + 默认日期分页**。
3. 校验 `Code` / `Message`（如 401 登录失效）。

---

## 5. Markdown 表格输出（Step D）

- 列表行来自响应：`Data` 数组或 `data` / `rows` / `items` 等（与旧版一致）。
- **表头**：`channel_query.py` 对已知英文字段名映射为与 CRM 一致的中文（见脚本内 `_COLUMN_HEADER_ZH`）；未知键保留原名。`|` 转义，换行改空格或 `<br>`。
- **0 条**：不画空表，说明筛选与日期建议调整。
- **回复结构（强制）**：**完整 Markdown 表格**为主交付物；摘要仅作前后缀。**不得**把表格改成口头提炼或精简列后的「渠道要点」——用户需要的是 **Markdown 表**，与脚本 stdout 一致。

## 安全与合规

- Token、工号属敏感信息：勿写入无关仓库；对话中默认不重复完整 token。
- **`scripts/.crm_token_cache.json`** 含明文 token，**勿提交**（已列入 `scripts/.gitignore`）；共享工作区时注意文件权限。
- 内网地址仅在用户环境可达时使用。

## 请求参数审计日志（脚本）

`scripts/channel_query.py` 在每次外呼前将**仅请求参数字段**追加写入一行 JSON（**不含** URL、**不含** Header/`logintoken`）：

| `op` | `params` 内容 |
| --- | --- |
| `crmLogin` | `employeeNo`（脱敏）、`sf_request_type` |
| `getCrmArea` | `areaName` |
| `getCrmTrade` | `tradeName` |
| `GetChannelOperationList` | POST 请求体键值（与现网 JSON 一致） |

- **默认文件**：`scripts/channel_query_audit.log`（与脚本同目录，自动 `mkdir` 父目录）。
- **环境变量** `CHANNEL_QUERY_AUDIT_LOG`：设为**绝对或相对路径**则写入该文件；设为**空字符串**则关闭审计。
- 审计写入失败**不阻断**主流程；日志文件勿提交仓库（按需 `.gitignore`）。

## 待定

- `HasVisit` 等枚举与现网取值是否一致。
- `GetChannelOperationList` 稳定字段路径与总条数字段。
- `crmLogin` 方法/Header 以网关最终文档为准。
