# 架构设计

本文描述 Ferry 的目标架构及已落地的职责边界。阶段 1–5 已实现运行配置、SQLite/DPAPI 存储、后台服务、提供商与认证、模型目录、协议转换与网关、管理 API 和 Codex/DSH 配置适配；阶段 6 增加 TypeScript 管理网页、离线生成类型和 FastAPI 同源托管。真实客户端调用尚待联调。

## 总体结构

Ferry 使用 Python 后端和 TypeScript/React 网页管理界面。网关与网页由同一本机服务提供，独立的 `service/` 管理程序负责后台生命周期。前端由 Vite 构建，页面通过共享 UI 原语组装。

```mermaid
flowchart LR
    C[Codex / DSH / 其他客户端] --> I[入站协议]
    I --> R[模型路由与请求执行]
    R --> O[出站协议与供应商适配]
    O --> P[Provider / ChatGPT 订阅]
    R --> U[用量与请求记录]
    W[管理网页] --> M[管理 API]
    M --> S[配置与凭据]
    S --> R
    M --> H[Harness 配置适配]
    D[Service Desk] --> L[独立 service 管理]
    L --> B[Ferry 后台进程]
```

## 职责边界

| 模块 | 职责 |
| --- | --- |
| 配置与凭据 | 连接、模型元数据、客户端接入意图及凭据存储 |
| 提供商适配 | 端点、认证、目录发现和确有依据的供应商差异 |
| 协议编解码 | 四类协议的请求、响应和 SSE 转换 |
| 请求执行 | 目标解析、发送、取消、资源释放和必要续聊状态 |
| 客户端接入 | Codex / DSH 配置投影、预览、应用与恢复 |
| 观测 | 从真实请求和响应提取状态、耗时、用量并记录 |
| 管理 API 与网页 | 提供用户操作入口，不承载隐藏的请求策略；前端类型从后端 Schema 自动生成，页面通过共享 UI 原语组装 |
| 服务管理 | 后台启停、状态检查、日志、运行记录和操作互斥 |

协议层不读取客户端配置文件，也不管理账号登录。客户端接入不参与每次生成请求的文件修改。观测层不决定模型选择或拒绝请求。

## 已实现的存储底座

`backend/storage/` 使用标准库 `sqlite3`，数据库位于数据目录的 `ferry.sqlite3`。每个连接启用 `foreign_keys=ON`，数据库使用 WAL；初始化在写事务中读取 `PRAGMA user_version`，当前版本为 3。新库依次执行迁移；版本 2 新增 `model_sources` 来源表，将版本 1 模型元数据保留为手动来源，路由标识不变。版本 3 将历史请求开始时间规范为带 UTC 时区的固定微秒 ISO 字符串，并建立时间/ID 以及提供商、模型、状态与时间/ID 的组合索引，支持正确排序与筛选；非法旧时间使迁移整体回滚，不猜测时区。拒绝高于当前支持版本的数据库，不自动降级。

存储边界包括提供商连接、独立凭据、模型路由与能力元数据、客户端接入快照，以及请求状态、耗时和上游用量记录。提供商删除时级联清理其模型和凭据，历史请求记录保留；未报告的用量以 NULL 表示。没有生成参数强制覆盖、预算或限额字段，也不存原始对话正文。生成执行结束时写入请求记录；`storage/requests.py` 提供共享筛选条件的稳定分页和 SQL 聚合，全部未知的用量合计仍为 NULL。

`backend/credentials.py` 使用 Windows 当前用户范围的 DPAPI，禁止交互提示，不提供明文回退。凭据与可能包含敏感内容的客户端配置快照先加密再入库，公开元数据不包含明文或密文载荷；只有内部显式读取接口返回解密内容。提供商端点等普通配置字段不能用于存放秘密，后续提供商适配需把认证材料交给凭据仓储。备份数据库不等于迁移 Windows 用户的 DPAPI 解密能力。

FastAPI lifespan 在启动时打开存储并建立共享出站 HTTP 客户端和领域服务，成功后才标记就绪；关闭时先撤销就绪状态、停止 OAuth 流程，再释放 HTTP 客户端和存储。仓储连接归创建它的线程所有，当前由后端事件循环持有，不直接跨线程传入同步路由。`/health` 只读取内存中的就绪、关闭状态和运行参数，不访问存储。服务管理接口见 [服务管理](service-management.md)。

## 已实现的提供商与目录边界

`backend/providers/registry.py` 定义预设、目的地址、协议和目录路径差异；`http.py` 统一解析出站凭据并负责订阅 401 后的一次刷新重试；`discovery.py` 解析四类目录及分页。`backend/auth/` 独立负责 ChatGPT 授权、DPAPI 持久化、取消、登出和令牌刷新，不读取 Codex 登录文件。

共享 `httpx.AsyncClient` 使用 `follow_redirects=False` 和 `trust_env=True`，沿用标准代理环境与 OS DNS，不建立地址固定、私网拦截或 Fake-IP 拦截层。基础地址校验限制 HTTP(S) 并拒绝 userinfo；ChatGPT 凭据仅发送至已确定的订阅目的地址。Google API Key 使用请求头而非 URL query。启动与健康检查不触发登录、模型发现或任何上游调用。

`backend/catalog.py` 获取完整目录后调用存储原子合并；同一提供商刷新串行，等待期间连接配置或认证身份改变则拒绝保存旧结果。模型元数据按手动、发现、静态、默认值的顺序取值，各来源独立持久化，支持清除某层覆盖。静态补充不猜测模型家族的上下文或 reasoning 档位；调用方可通过管理 API 或内部接口维护已确认的静态值。具体接口、缺失条目处理和认证生命周期见 [提供商与认证](providers.md)。

## 管理接口与 Schema

`backend/api/` 按提供商、订阅、模型和观测组织 `/api/...` 路由，全部使用 async 处理器，与仓储共用事件循环。API 仅编排领域接口和公开 DTO，不复制认证或目录合并逻辑。`common.py` 提供错误模型及脱敏边界；422 不回显输入、validator ctx 或未知字段名，所有管理响应禁止缓存，浏览器写请求校验同源。提供商 DTO 使用 `Credentials.has()` 判断 API Key 的存在性，不解密；只有专用的 API Key 读取接口解密生成遮罩预览。ChatGPT 直达登录入口可自动创建默认单账号连接；公开摘要只显示脱敏账号标签，不输出内部账号 ID、令牌或回调。

`backend/openapi.py` 在不加载运行配置、不启动 lifespan 的独立 FastAPI 实例中挂载相同管理路由，输出确定性的 UTF-8 OpenAPI JSON，包含 Harness 端点。离线导出不创建存储、DPAPI 实例或出站客户端，也不发现或读取客户端配置。`frontend` 的 `generate:api` 命令调用此入口并通过 openapi-typescript 生成纳入版本控制的纯类型定义，薄 fetch 客户端和页面共用这一契约；具体路径与分页/错误契约见 [管理 API](management-api.md)。

## 管理网页与同源托管

`frontend/src/` 按应用外壳（`app/`）、功能模块（`features/`）、共享控件（`components/`）和 API 契约（`api/`）划分职责。用量、提供商、客户端模块各自拥有页面状态、专用组件和响应式样式，共享层不依赖功能模块。应用外壳采用顶部三页导航，默认展示用量与错误，另外两页分别负责提供商与模型管理、客户端接入。顶部通过 `/health` 轮询展示服务状态。主题偏好由前端保存在浏览器本地，统一解析为浅色或深色后应用于 Radix Themes 和页面根节点。主题菜单、页面路径与开发命令见 [前端开发](frontend.md)。

提供商与模型页面把连接、认证和所属模型目录放在同一工作区，ChatGPT 订阅与其他提供商同级呈现；添加订阅时直接发起授权，由后端自动建立连接。Radix Themes 与共享 UI 组件统一表单、表格和弹窗，Lucide 提供通用图标。React Query 管理服务端状态、轮询和写入后的缓存刷新；React Router 管理页面导航。完整的 API Key 与手动 OAuth 回调只作为写入表单内容使用，不存入浏览器持久化存储。Harness 预览与应用绑定同一组目标、选项和 revision，用户修改输入后必须重新预览。

工具链继承全局 `machine-rebuild` 基线：Node 26.13.1、pnpm 12.21.0、ESLint 10.15.0、Prettier 3.10.1，并复制适配共享 ESLint/Prettier 配置。TypeScript + React + Vite、Radix Themes、Lucide、React Router、React Query 和 openapi-typescript 是 Ferry 本项目选择，分别服务于类型化页面开发、共享交互与样式、统一图标、页面导航、远端状态管理及后端契约复用。依赖和锁文件由 `frontend/package.json`、`pnpm-lock.yaml` 管理，开发与生成命令见 [前端开发](frontend.md)。

`backend/frontend.py` 在 `frontend/dist/index.html` 存在时，把静态托管挂到所有后端路由之后。无扩展名的网页路径回退到入口 HTML；缺失资源保持 404，目录穿越不回退。保留 `/api`、`/v1`、`/chat`、`/responses`、`/messages`、`/models`、`/health`、`/docs`、`/redoc` 和 `/openapi.json` 命名空间，未知后端路径也不会变成网页。没有构建产物时不挂载前端，后端独立运行不受影响。Vite 开发服务器代理 `/api` 和 `/health`，生产服务使用同源相对路径请求。

## 请求与转换

`backend/protocols/ir.py` 定义请求、内容块与响应；`requests.py`、`responses.py` 分别负责协议入口解析及目标编码，`sse.py` 与 `stream_*` 负责增量事件和旁路观测。`backend/gateway/` 负责路由、HTTP 执行、断开取消、请求记录和目标绑定的内存历史；提供商端点及订阅兼容集中在 `backend/providers/generation.py`、`chatgpt.py`，认证与首响应 401 重试继续复用 `http.py`。实际字段和组合见 [协议支持](protocols.md)。

模型解析优先精确 `route_id`，其次匹配唯一 `native_model_id`；歧义明确报错。模型可见性影响目录展示，不作为调用权限。生成请求统一使用流式 HTTP 所有权管理，连接/写入/连接池等待超时分别为 10/30/10 秒，读取空闲超时 300 秒，无整次生成总时长上限。ASGI 断开在等待响应头、读取非流式响应和转发 SSE 时都会取消上游任务并关闭连接。

Responses 历史绑定提供商、原生模型、协议端点和认证身份，默认最多 128 条、30 分钟、总计 16 MiB；`store=false` 不保留续聊历史。工具签名另有 128 条、30 分钟、4 MiB 的绑定缓存，恢复时核对调用 ID、函数名及参数。公开响应不输出其他提供商的不透明签名；历史与签名只在内存中，服务关闭时清除，不改变 SQLite schema 版本。

路由先将客户端模型标识解析为明确的连接和原生模型 ID，再确定上下游协议及认证方式。协议相同时优先采用原生路径，仅做必要的模型替换、认证和兼容处理；不能为了统计而强制将原生响应解码后重建。

跨协议路径采用统一的请求与事件表示连接各协议适配器，避免为每一对协议复制一套转换。统一表示围绕已支持的语义设计：消息、文本、图片、函数调用、调用结果、reasoning、结束状态和用量。它不能成为丢弃未知或不可表达能力的借口；是否可转应在相应边界明确判断。

流式适配保留工具调用关联、参数增量、结束与错误语义。客户端取消应传递到真实上游请求，发送结束后释放连接。重试不能在已经向客户端交付内容后无条件重放生成，也不能悄悄更换模型。

Responses 的服务端续聊句柄与无状态上游之间需要显式的历史处理。仅保留客户端兼容真正需要的状态；模型或账号绑定的不透明 reasoning、签名和续聊状态不能无条件跨目标重放。

Google GenAI 第一版仅实现出站编码及上游响应/SSE 解码，不实现入站网关入口，后续有实际客户端需求再按同一 IR 扩展。各协议的支持矩阵应随实现记录实际可用组合与缺口。

## 认证与参数

API 凭据与 ChatGPT OAuth 分开适配。ChatGPT 使用 Ferry 自己的单账号授权与刷新流程，不依赖 Codex 的认证文件。凭据采用适合当前 Windows 用户的保护方式，不进入公开 DTO、请求日志或版本控制。

参数优先级以客户端显式意图为准。客户端未指定时沿用目标服务默认；协议必填字段可根据模型能力补齐。供应商兼容规则集中在对应适配边界，避免把模型名称判断散布到通用路由和控制台。

模型能力元数据用于展示、验证和合法映射，不等同于强制生成偏好。未支持的能力应返回可理解的错误或明确限制，不能自动启用 sidecar 或 fallback 补齐。

## Harness 集成

每个 Harness 有独立 adapter，管理字段、文件格式与恢复记录各有明确所有者。预览展示具体修改，应用后记录所管理内容；恢复撤销 Ferry 的修改并保留无关内容。接入保存、应用失败和网关运行状态分别反馈。

`backend/harness/codex.py` 使用 tomlkit 管理根路由字段、Ferry provider 的必要字段、独立模型目录及显式 subagent 默认模型/角色投影；`dsh.py` 使用 ruamel.yaml 只管理 Ferry provider 片段，支持桌面 profile 和 legacy settings。两者处理自己的解析、所有权检查及选择性恢复，不读取客户端登录文件。`manager.py` 负责显式目标、有效模型筛选、预览 revision、操作互斥、DPAPI 写前记录和失败回滚；`files.py` 负责受限读取与原子替换。`api/harness.py` 使用既有管理错误和 Schema 契约，所有处理器仍在后端事件循环调用仓储。

恢复状态复用 schema v3 的 `Storage.harness`，不增加数据库版本。快照的原文和应用结果只以 DPAPI 密文保存，公开 DTO 只给文件路径与托管新值摘要。再次应用会按当前未托管内容更新可恢复基线；字段释放后重新取得所有权时，保留新的原值。发生中断或冲突时保留写前记录，不强制覆盖外部编辑。详细所有权、客户端锁及中断恢复语义见 [Harness 接入](harness.md)。

Codex adapter 负责路由设置、有效模型目录和必要的 subagent 配置投影；目录候选、默认模型和角色设置分开。候选数量限制属于 Codex 版本行为，不硬编码为 Ferry 配置列表的上限。DSH adapter 只维护自己的 provider 片段。客户端配置同步不要求网关理解或调度客户端的 Agent 工作流。

## 服务管理与 Service Desk

沿用现有 Inkwell 等项目的独立 Python `service/` 模式。管理程序能脱离 Service Desk 使用，提供 `start`、`stop`、`restart`、`status`；后台启动不依赖计划任务。

Service Desk 通过项目根目录、项目解释器、模块名、网页 URL 和健康检查 URL 接入，不需要 Ferry 专用分支。目标契约：

- 生命周期调用为 `python -m service start|stop|restart --json`；深度状态查询为 `python -m service status`，输出版本化 JSON。
- `state` 使用 `running`、`stopped`、`warning`、`unknown`。生命周期结果包括匹配的 `action`、`ok`、最终状态，以及 `detail`、`pid`、`port` 等适用字段。
- `GET /health` 返回版本 1 JSON，包含 `schema_version`、`ok`、`service: "ferry"`、`pid`、`port`、`detail`；健康为 HTTP 200，降级或不可用为 503。探测保持轻量，不调用上游模型或触发登录。
- Ferry 自己维护进程身份核验、健康检查、正常关闭、运行记录、日志和生命周期互斥，不能只凭 PID 杀进程。
- 可选登录计划任务调用同一启动入口，不形成第二套进程管理逻辑；停止当前实例与取消登录自启分开。

本机现有契约参考：`E:/Projects/agent-workspace/machine-rebuild/service-desk/docs/service-integration.md`；实现参考：`E:/Projects/novel/inkwell/service/`。实施时核对实际 JSON 字段与退出码，本文不取代接入联调。

## 参考代码与验证

- Inkwell `backend/llm/`：参考多协议客户端的职责划分、请求编码和流式事件解析。
- OpenCodex Lite `backend/`：参考三协议网关、ChatGPT 订阅、Harness 接入及恢复的已有行为。
- OpenCodex 上游 Google adapter：参考 Google 原生请求、工具、reasoning 和流式兼容。

参考现有代码不意味着继承其所有产品策略；复制源码时保留适用许可证和版权声明。

验证重点是实际客户端经过 Ferry 完成多 provider 调用：流式文本、工具调用与多轮续接、参数表达、取消和错误反馈、ChatGPT 刷新、客户端配置恢复，以及 Service Desk 启停。编译或单元检查通过不等同于这些使用流程已经验收。新增或修改测试需先按项目协作规则取得批准。
