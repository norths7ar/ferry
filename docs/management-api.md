# 管理 API 与离线 Schema

阶段 4 提供 `/api/...` 管理接口，阶段 5 增加 Harness 接入接口，供后续网页调用；当前没有前端工程或占位业务路由。所有处理器为异步函数，在后端事件循环上调用同线程 SQLite 仓储。请求、响应与错误均有 Pydantic Schema；生成协议入口仍由独立网关处理。

## 接口目录

| 方法与路径 | 用途 | 成功状态 |
| --- | --- | --- |
| `GET /api/overview` | 就绪与监听信息、提供商/模型数量、订阅摘要、最近 24 小时汇总及最新 10 条请求 | 200 |
| `GET /api/providers/presets` | 内置预设、展示名、变体、默认地址和协议信息 | 200 |
| `GET /api/providers` | 提供商列表 | 200 |
| `POST /api/providers` | 创建提供商；可省略 ID，由后端生成 | 201 |
| `GET /api/providers/{provider_id}` | 连接详情与 `has_api_key` | 200 |
| `PATCH /api/providers/{provider_id}` | 修改名称、协议或地址；ID 与 kind 不可变 | 200 |
| `DELETE /api/providers/{provider_id}` | 删除连接及其模型、凭据；允许删除最后一个 | 204 |
| `GET /api/providers/{provider_id}/api-key` | 读取 API Key 遮罩预览 | 200 |
| `PUT /api/providers/{provider_id}/api-key` | 单独设置 API Key | 200 |
| `DELETE /api/providers/{provider_id}/api-key` | 清除 API Key | 200 |
| `POST /api/providers/{provider_id}/models/refresh` | 发现并合并该提供商目录，返回模型与来源 | 200 |
| `GET /api/chatgpt` | 独立订阅状态；未配置时不创建连接 | 200 |
| `POST /api/chatgpt/login` | 自动建立默认订阅连接并启动浏览器/设备授权 | 202 |
| `POST /api/chatgpt/callback` | 提交手动回调 URL，仅作为请求输入 | 202 |
| `POST /api/chatgpt/cancel` | 取消当前授权流程 | 200 |
| `POST /api/chatgpt/logout` | 登出并撤销进行中的授权；没有连接时幂等 | 200 |
| `GET /api/models` | 全部模型，或以 `provider_id` 筛选 | 200 |
| `POST /api/models/static` | 按提供商与原生模型 ID 添加或更新静态元数据 | 200 |
| `PATCH /api/models/manual` | 按 `route_id` 设置指定手动字段 | 200 |
| `POST /api/models/clear-overrides` | 清除 manual/static 的全部或指定字段 | 200 |
| `DELETE /api/models?route_id=...` | 删除路由，保留历史请求记录 | 204 |
| `GET /api/requests` | 筛选与分页查询请求记录 | 200 |
| `GET /api/requests/summary` | 同条件汇总请求、状态及已报告用量 | 200 |

模型路由可能含斜杠，因此编辑操作在 JSON body 中接收 `route_id`，删除操作使用 query 参数，不要求前端将它拼为路径段。删除一个模型后，后续目录刷新仍可重新发现并建立它。

Harness 另提供 `GET /api/harness/codex`、`GET /api/harness/dsh`，以及各自的 `POST /preview`、`POST /apply`、`POST /restore`。它们返回状态、逐文件托管摘要和可选的预览 revision 校验，不返回原配置或恢复快照。所有接口均为 200 成功响应，冲突使用统一 409 错误；路径覆盖、Codex options 和恢复细节见 [Harness 接入](harness.md)。这些端点自动包含在离线 Schema 中，导出不会读取客户端目录。

## 凭据与授权流程

提供商 DTO 只返回 `has_api_key`，不为判断存在性解密 API Key。仅专用 GET 接口解密以生成遮罩预览，返回 `configured` 与 `preview`：未配置时 `preview` 为 `null`；密钥至少 16 个字符时保留首尾各 4 个字符，中间使用固定遮罩，较短时只返回遮罩。设置密钥的请求字段为 `api_key`，密钥以 DPAPI 加密保存，完整密钥不随管理响应返回。

管理配置拒绝 URL userinfo 和常见凭据 query 参数；普通 query 参数保留。旧配置公开展示时会移除 URL userinfo、敏感 query 和 fragment。凭据应通过专用入口设置，不放在地址、名称或模型元数据中。

ChatGPT 登录不要求先建立连接。提交 `{"method":"browser","open_browser":true}` 可启动浏览器授权；`method="device"` 启动设备流程。`open_browser` 默认 false，便于网页自行打开返回的授权地址；设备流程返回用户可输入的验证码。登录启动响应仅包含此次操作必需的 `authorization_url`、`user_code`、浏览器启动/手动回调提示与状态。它不包含 access/refresh token、设备授权秘密或提交后的回调 URL。轮询 `GET /api/chatgpt` 查看流程结果，手动回调通过 `{"callback_url":"..."}` 提交，不放在 query 中。

状态摘要只显示配置、登录、需重新认证、流程、过期时间和可选脱敏账号标签（例如 `j***@example.com`），不公开内部账号 ID。标签来自已有 token 的展示声明，不用于认证或账号绑定；旧凭据没有标签时返回 null。删除订阅提供商前先取消授权并登出，不会留下迟到的登录结果。

所有管理响应使用 `Cache-Control: no-store`。浏览器管理写请求携带 Origin 时必须同源，避免外部网页通过简单 POST 触发登出或取消；没有 Origin 的本机脚本仍可调用。当前接口面向受信任的本机调用者，尚未提供远程访问认证，不应直接暴露到不受信任网络。

## 模型来源与观测

模型 DTO 包含最终合并值，以及 `sources.manual`、`sources.discovered`、`sources.static` 和 `sources.listed`。各来源只序列化明确设置过的字段；显式 null 与未设置字段保持区别。合并顺序仍为手动 > 发现 > 静态 > 默认。清除覆盖后重新使用较低优先级来源，静态添加可更新同一个原生模型已有的路由。目录刷新等待期间若连接或认证身份改变，旧结果不会落库。

请求与汇总接口共享 `provider_id`、`model_id`、`status`、`start`、`end` 筛选；模型过滤使用请求记录中的原生模型 ID。时间要求带时区 ISO 8601，范围为 `[start, end)`。分页默认 `limit=50, offset=0`，limit 为 1–500；按开始时间降序、请求 ID 降序稳定排序，返回 items、total、limit、offset。

汇总返回 total_requests、error_count、status_counts，以及 input_tokens、output_tokens、reasoning_tokens、cached_input_tokens。error_count 只计 `status="error"`，取消单独出现在状态计数中。token 字段只 SUM 已报告值；全部未知或无匹配请求时为 null，真实的 0 保留为 0。部分请求报告用量时返回已报告部分的合计，不宣称是估算的完整用量。不加入价格、预算或消费限制。

## 错误契约

错误格式统一为：

```json
{"error":{"code":"validation_error","message":"Request validation failed","fields":[{"loc":["body","api_key"],"message":"Invalid field value"}]}}
```

422 只给出字段位置和固定安全消息，不包含 input、validator ctx 或原始异常文本；未知字段名替换为 `<unknown>`，防止把错误放入字段名的秘密回显。其余错误包含稳定 code、简短消息与空 fields。不存在、冲突、外部授权失败、未就绪等分别使用 404、409、502、503；完整响应定义以 OpenAPI 为准。

## 离线导出

在仓库根目录运行：

```powershell
uv run --locked python -m backend.openapi
uv run --locked python -m backend.openapi --output openapi.json
```

不指定输出路径时向 stdout 写 UTF-8 JSON；指定路径时写入该文件，父目录需已存在。导出仅包含管理 API，由前端 `openapi-typescript` 直接消费；服务运行时的 `/openapi.json` 还包含生成入口和健康检查。离线入口构建相同的管理路由与 Schema，但不导入应用运行配置、不进入 lifespan、不初始化 DPAPI 或 SQLite、不建立 HTTP 客户端，也不访问网络。排序后的 JSON 在同一代码和依赖版本下确定性一致。

## 验证边界

已用隔离 SQLite/DPAPI 与 MockTransport 验证管理 CRUD、最后一个提供商删除、模型来源维护及刷新、浏览器/设备授权与回调、取消登出、422 脱敏、观测分页过滤与 nullable 汇总。已独立审查并复验跨 Origin 写保护和凭据改变后的目录刷新拒收；离线导出已验证 stdout/文件字节一致，以及数据库/网络调用陷阱不触发。临时验证不作为永久测试文件保留。网页已通过隔离数据和模拟上游完成主要管理交互验证，详见 [前端开发](frontend.md)。真实账号授权、提供商调用与客户端生成流程尚未验收。
