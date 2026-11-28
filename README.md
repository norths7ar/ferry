# Ferry

个人使用的本机模型网关：聚合多个 provider，为 Codex、DSH 等客户端提供统一接入，并完成必要的协议转换。

Ferry 是独立项目，不再作为 OpenCodex Lite 分支发展。它围绕作者实际使用的功能重新设计，不继承原版的完整产品范围。ChatGPT 订阅接入是核心能力，模型的生成意图由客户端决定，网关负责连接、兼容与观测。

## 当前状态

阶段 1 已建立本地 SQLite 配置与记录存储、Windows 当前用户 DPAPI 凭据保护，以及可独立启停的后台服务。阶段 2 增加提供商预设、出站认证、Ferry 独立单账号 ChatGPT OAuth 与令牌刷新，以及模型目录发现和元数据合并。阶段 3 增加三类生成入口、四类上游协议适配、模型路由、受限 Responses 续聊及基础观测记录。阶段 4 增加 `/api/...` 管理接口、观测筛选与汇总，以及离线 OpenAPI 导出。阶段 5 增加 Codex/DSH 配置接入的状态、预览、应用、恢复与冲突检测。网页尚未实现；真实客户端调用仍需单独联调。

## 本地运行

使用项目声明的 Python 3.14 和 uv，在仓库根目录执行 `uv sync --locked` 后运行：

```powershell
uv run --locked python -m service start --json
uv run --locked python -m service status
uv run --locked python -m service restart --json
uv run --locked python -m service stop --json
```

默认监听 `127.0.0.1:18083`，数据保存在仓库根 `data/`。运行参数、日志位置及 Service Desk 接入配置见 [服务管理](docs/service-management.md)。当前没有管理网页，健康检查地址为 `http://127.0.0.1:18083/health`。

## 目标能力

- 保留 OpenCodex Lite 的提供商接入，包括 ChatGPT 订阅，并增加 Google AI Studio API。
- 客户端入口支持 OpenAI Chat Completions、OpenAI Responses、Anthropic Messages 的部分对话生成语义；上游协议额外支持 Google GenAI（第一版暂不做 Google GenAI 入站）。
- 提供简洁的网页管理界面，管理连接、模型、客户端接入及用量记录。
- 保留 Codex、DSH 一键接入与恢复，按客户端实际机制投影模型目录与 subagent 候选。
- 通过独立的 Python `service/` 管理后台运行，接入现有 Service Desk；可选 Windows 登录自启，无需注册全局命令。

## 文档

- [产品范围](docs/product.md)：使用流程、第一版范围与功能边界。
- [架构设计](docs/architecture.md)：模块职责、协议处理、客户端适配和服务管理契约。
- [提供商与认证](docs/providers.md)：阶段 2 的领域接口、OAuth 生命周期、模型元数据来源与验证范围。
- [协议支持](docs/protocols.md)：生成入口、原生与跨协议路径、字段矩阵、续聊与错误边界。
- [管理 API](docs/management-api.md)：运行概览、提供商/订阅/模型管理、观测查询与 `python -m backend.openapi` 离线导出。
- [Harness 接入](docs/harness.md)：Codex/DSH 托管范围、路径覆盖、预览、可逆应用与恢复边界。
- [开发约束](AGENTS.md)：开发时必须遵循的范围、工具链和协作规则。
