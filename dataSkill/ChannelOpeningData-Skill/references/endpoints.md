# 接口速查（基址以环境可达为准）

## 1. 登录取 Token — `crmLogin`

- **方法**：GET（若实际为 POST，按网关文档改）
- **URL**：`https://filebase.sundray.com/sf/api/report/crmLogin?employeeNo=61985&sf_request_type=fetch`
- **成功**：JSON 顶层 `Code === 0`，`Data` 为 token 字符串（字段名 **大写** `Code` / `Message` / `Data`）

## 2. 销售区域 — `getCrmArea`

- **方法**：GET
- **URL**：`http://200.200.0.76/sd/index.php/api/agent/getCrmArea?areaName={areaName}`
- `areaName` 须 UTF-8 URL 编码（如中文）
- **成功**：`code === 0`，列表在 `data` 数组；多条取 **`data[0]`**，读取 `AreaID`、`AreaName`

## 3. 行业 — `getCrmTrade`

- **方法**：GET
- **URL**：`http://200.200.0.76/sd/index.php/api/agent/getCrmTrade?tradeName={tradeName}`
- **成功**：`code === 0`，多条取 **`data[0]`**，读取 `TradeID`、`TradeName`

## 4. 渠道运营列表 — `GetChannelOperationList`

- **方法**：POST
- **URL**：`http://crm.sundray.com/ApiCore/SalesChannel/GetChannelOperationList`
- **Header**：
  - `logintoken: {第一步 Data 中的 token}`（头名全小写）
  - `Content-Type: application/json`

### 请求体模板

将 `{AreaID}`、`{TradeID}`、`{Year}`、`{BeginDate}`、`{EndDate}`、`{PageIndex}`、`{PageSize}` 替换为实际值；其余空串表示不按该维度筛选（与后端约定一致）。

```json
{
  "Year": "{Year}",
  "AreaID": "{AreaID}",
  "ChannelName": "",
  "Source": "",
  "BeginDate": "{BeginDate}",
  "EndDate": "{EndDate}",
  "TradeID": "{TradeID}",
  "CityName": "",
  "ChannelManager": "",
  "ChannelRelation": "",
  "ChannelLevel": "",
  "HasOpportunity": "",
  "HasPerformance": "",
  "HasAiLead": "",
  "HasVisit": "",
  "HasTrain": "",
  "FocusOn": "",
  "ReturnChaOpen": "1",
  "PageIndex": 1,
  "PageSize": 20
}
```

`PageIndex` / `PageSize` 使用数字类型若后端要求整数；若接口要求字符串，与现网 curl 保持一致。
