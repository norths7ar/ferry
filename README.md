# Ferry

Ferry 是一个面向 Windows 本机的轻量多协议模型网关。它把多个模型提供商与独立 ChatGPT 订阅聚合在同一本机入口，为 Codex、DSH 等客户端提供统一接入、必要的跨协议转换、可逆的客户端配置托管与本地用量观测。

## 为什么选择 Ferry

- **本地优先，凭据不落明文**：所有配置、模型目录与请求记录存储在本地 SQLite 数据库中，API Key、OAuth 令牌与客户端配置快照均使用当前 Windows 用户的 DPAPI 加密保护，服务默认仅监听 `127.0.0.1`。
- **客户端决定生成意图**：网关只处理连接、认证、必要兼容与观测，不擅自覆盖客户端的推理强度（effort）、不施加黑盒预算或消费阻断，也不做静默换模型。
- **三入四出协议转换与单模型协议覆盖**：入站支持 OpenAI Chat Completions、OpenAI Responses 与 Anthropic Messages，出站额外支持 Google GenAI；聚合端点（如 OpenCode Zen / Go）支持按单模型覆盖出站协议，并可结合 `models.dev` 本地缓存自动补全上下文长度、输入模态与协议映射。
- **可逆的客户端配置托管**：内置 Codex 与 DSH 接入适配，变更前先预览受影响的配置文件与字段摘要，按对应 revision 原子写入，并保留加密快照随时恢复原配置；检测到外部手动修改时拒绝盲目覆盖。

## 核心能力

- **提供商与模型目录**：内置 OpenAI、ChatGPT 订阅（独立单账号 OAuth，不干扰 Codex 自身登录）、DeepSeek、MiMo、OpenCode Zen、OpenCode Go、Google AI Studio 与自定义兼容端点；保存 API Key 后自动触发连通性验证并拉取模型，元数据按 `手动 > 上游发现 > models.dev 缓存 > 默认` 合并。
- **同源管理网页**：由同一 FastAPI 服务托管。打开默认进入**用量与错误**（`/`），也可通过顶部导航进入**提供商与模型**（`/providers`）或**客户端接入**（`/clients`）。
- **独立后台生命周期**：提供 `python -m service` 启停与状态管理 CLI（`start` / `stop` / `restart` / `status`）与 `/health` 健康检查，不注册全局命令。

## 快速开始

### 环境准备

- Windows 11，Python `3.14` 与 `uv`
- 若需从源码构建管理网页，还需 Node.js `26.13.1` 与 `pnpm` `12.21.0`

### 1. 安装依赖并构建前端

```powershell
uv sync --locked

cd frontend
pnpm install --frozen-lockfile
pnpm generate:api
pnpm build
```

没有 `frontend/dist` 时，网关与管理 API 仍可独立运行。

### 2. 启动本机服务

```powershell
uv run --locked python -m service start --json
uv run --locked python -m service status
uv run --locked python -m service restart --json
uv run --locked python -m service stop --json
```

默认监听 `http://127.0.0.1:18083`，打开浏览器即可管理提供商、模型目录、客户端接入与用量记录；健康检查位于 `/health`。运行数据默认保存在仓库根 `data/`。

## 进一步阅读

- [产品范围](docs/product.md)：目标定位、使用流程与功能边界。
- [架构设计](docs/architecture.md)：模块职责、协议处理、客户端适配与服务管理契约。
- [提供商与认证](docs/providers.md)：预设连接、ChatGPT OAuth、`models.dev` 缓存与元数据合并。
- [协议支持](docs/protocols.md)：三入四出协议矩阵、单模型协议覆盖、字段语义与续聊边界。
- [管理 API](docs/management-api.md)：`/api/...` 接口契约与离线 OpenAPI 导出。
- [Harness 接入](docs/harness.md)：Codex / DSH 托管范围、预览、可逆应用与冲突保护。
- [前端开发](docs/frontend.md)：前端工具链、共享界面与离线类型生成。
- [服务管理](docs/service-management.md)：运行参数、日志路径与生命周期 CLI 契约。
- [开发约束](AGENTS.md)：协作者与 Agent 开发约束。
