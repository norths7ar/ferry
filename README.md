# Ferry

个人使用的本机模型网关：聚合多个 provider，为 Codex、DSH 等客户端提供统一接入，并完成必要的协议转换。

Ferry 是独立项目，不再作为 OpenCodex Lite 分支发展。它围绕作者实际使用的功能重新设计，不继承原版的完整产品范围。ChatGPT 订阅接入是核心能力，模型的生成意图由客户端决定，网关负责连接、兼容与观测。

## 当前状态

项目处于设计阶段。仓库目前只有初始文档，尚无可运行程序、安装流程或已验收的协议支持。以下文档描述目标设计，不是已实现功能清单。

## 目标能力

- 保留 OpenCodex Lite 的提供商接入，包括 ChatGPT 订阅，并增加 Google AI Studio API。
- 客户端入口支持 OpenAI Chat Completions、OpenAI Responses、Anthropic Messages 的部分对话生成语义；上游协议额外支持 Google GenAI（第一版暂不做 Google GenAI 入站）。
- 提供简洁的网页管理界面，管理连接、模型、客户端接入及用量记录。
- 保留 Codex、DSH 一键接入与恢复，按客户端实际机制投影模型目录与 subagent 候选。
- 通过独立的 Python `service/` 管理后台运行，接入现有 Service Desk；可选 Windows 登录自启，无需注册全局命令。

## 文档

- [产品范围](docs/product.md)：使用流程、第一版范围与功能边界。
- [架构设计](docs/architecture.md)：模块职责、协议处理、客户端适配和服务管理契约。
- [开发约束](AGENTS.md)：开发时必须遵循的范围、工具链和协作规则。
