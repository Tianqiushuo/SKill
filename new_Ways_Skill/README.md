# SyncCaster 新增平台配置：工作流程

本文档说明在 SyncCaster 源码树（或与开源 SyncCaster 集成的前端/扩展项目）中，为「多平台发布 / 内容适配 / 账号」接好一个新平台时，应遵循的**固定顺序**与**必改位置**。实现完整联通时，通常需要动到多处代码，而不是单一配置文件。

---

## 总览：配置分几层

| 层次 | 作用 | 主要文件 / 位置 |
|------|------|------------------|
| 类型 | 全仓库统一平台 ID | `packages/core/src/types/index.ts` → `PlatformId` |
| 能力矩阵 | 正文用 MD 还是 HTML、公式/图片策略、core 侧 `createAdapter` | `packages/core/src/platforms/configs.ts` |
| 发布适配器 | 扩展里 transform、DOM 填稿、registry | `packages/adapters/src/<平台>.ts`、`packages/adapters/src/index.ts` |
| 图片策略 | 二进制上传 / 站内粘贴上传、体积与格式 | `packages/core/src/assets/platform-strategies.ts` |
| 账号与手动发文 | 登录页、主页、URL 匹配、降级打开编辑页 | `apps/extension/src/background/account-service.ts` |
| 会话检测（可选） | Cookie / API 检测登录态 | `apps/extension/src/background/platform-api.ts` 等 |
| 剪藏采集（可选） | 从文章页抓正文进编辑器 | `packages/core/src/collector/platform-rules.ts` |
| 扩展权限 | 能注入脚本、能请求哪些站 | `apps/extension/src/manifest.ts` 等 |

---

## 推荐执行顺序

按下面顺序做，依赖更清晰，也便于自测。

### 1. 确定平台 ID 并写入类型

- 在 `PlatformId` 中增加新的字符串字面量（如 `'myplatform'`）。
- 全项目所有 `Record` 的 key、适配器 `id`、图片策略 key 必须与此**完全一致**；带连字符的 ID 在部分对象里需用引号键（如 `'tencent-cloud'`）。

### 2. 能力矩阵 `PLATFORM_CONFIGS`（需要 core 内容适配时必做）

- 文件：`packages/core/src/platforms/configs.ts`。
- 实现 `PlatformCapability`：`support`（markdown/html/latex/外链图/上传图/富文本）、`limits`（可选）、`strategy`（`mathRendering`、`imageSource`、`outputFormat`）。
- **说明**：background 里若调用 `createAdapter(platformId)`（见 `content-processor-v2`），仅识别 `PLATFORM_CONFIGS` 中存在的 ID；缺条目会报 *Unknown platform*。

### 3. 图片上传策略

- 文件：`packages/core/src/assets/platform-strategies.ts` → `platformImageStrategies`。
- 选择 `binaryUpload`（填接口 URL、字段名、`responseParser`）或 `domPasteUpload`（填 `editorUrl`、`editorSelector`、`timeoutMs`）。
- 新平台若缺这一条，链路上的图片处理可能不完整。

### 4. 发布适配器（扩展发布）

- 新建 `packages/adapters/src/<平台>.ts`，实现 `PlatformAdapter`（见 `packages/adapters/src/base.ts`）。
- 至少包含：`id`、`name`、`kind`、`capabilities`、`ensureAuth`、`transform`、`publish`（DOM 模式常配合 `throw`，真实填稿在 `dom.fillAndPublish`）。
- 若有 DOM 自动化：`dom.matchers`、`dom.fillAndPublish`；复杂站点可加 `getEditorUrl`、`createDraft`。
- 在 `packages/adapters/src/index.ts` 中 **export** 并 **`registry.register(...)`**。

### 5. 账号与手动发布降级

- 文件：`apps/extension/src/background/account-service.ts`。
- 在 **`PLATFORMS`** 中增加：`loginUrl`、`homeUrl`、`urlPattern`。
- 在 **`getManualPublishUrl`** 中增加发文编辑页 URL（若缺，手动打开发文页会返回 null）。

### 6. 登录 / Cookie 检测（按需）

- 若希望在未打开发文页时也能判断登录态，在 `platform-api.ts` 等处补充 `COOKIE_CONFIGS` 等平台相关映射。

### 7. 网页剪藏规则（按需）

- 若要从站点文章 URL 采集正文：在 `packages/core/src/collector/platform-rules.ts` 增加 `PlatformRule`（`urlPatterns`、`contentSelectors`、`titleSelector` 等）。

### 8. 扩展清单与权限

- 更新 `manifest` 中的 `host_permissions`、`content_scripts.matches`，覆盖发文页 / 编辑器域名。

### 9. 其它引用（按需）

- 默认发布账号映射等与 `PlatformId` 相关的类型。
- 前端或嵌入页若写死平台列表，需同步新 ID。
- 相关单测中的平台枚举数组按需更新。

---

## 常见遗漏

- **只加了 `packages/adapters` 适配器，未加 `PLATFORM_CONFIGS`**：core 侧多平台适配 / `createAdapter` 仍会失败。
- **`platformImageStrategies` 未配置**：图片路径可能不符合该平台习惯。
- **`getManualPublishUrl` 未配置**：降级「手动打开发文页」不可用。
- **两套适配器概念**：`@synccaster/core` 里基于 `PlatformCapability` 的 Markdown/HTML 适配器，与 `packages/adapters` 里用于扩展发布的 `PlatformAdapter` **职责不同**；完整接入通常两条线都要覆盖。

---

## 与 Agent Skill 的配合

将上述顺序固化为 Skill 时，建议：

- **触发条件**：在 SyncCaster 仓库中新增发布平台、对接新站点编辑器、或扩展多平台导出与图片策略时。
- **硬性步骤**：按本文「推荐执行顺序」第 1～8 步逐项勾选；可选步骤单独标注。

后续可将完整 Skill 正文写入独立的 `SKILL.md`（含触发语与约束），本 README 仅保留**工作流程**入口。
