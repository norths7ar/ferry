# Ferry 开发约束

## 开始工作

先读 `README.md`、`docs/product.md` 和 `docs/architecture.md`。产品文档定义范围，架构文档定义职责边界；当前文档描述目标设计，不代表功能已经实现。用户后续明确决定优先，实施后同步更新受影响文档。

## 产品与范围

- Ferry 是独立的个人模型网关，不继续维护 OpenCodex Lite 的产品兼容范围。
- 保留已确定的提供商、ChatGPT 订阅、三类入站协议（OpenAI Chat / OpenAI Responses / Anthropic Messages）与四类上游协议（含 Google GenAI）的部分对话生成语义，以及 Codex / DSH 接入；不要未经讨论删减这些能力。
- 不因参考项目已有代码而加入新功能、设置开关、兼容分支或“待实现”页面。涉及功能增减或用户可见语义变化，先讨论再实施。
- 客户端决定生成意图，网关处理连接和必要兼容。不自行恢复 effort 强制覆盖、工作流预算、消费阻断、sidecar 或自动换模型等策略。
- 前端围绕实际需求重新设计，不照搬原版页面和信息架构。坚持跨页面一致性：用共享 UI 原语统一样式和交互，不按页面手写大段私有 CSS 或裸表单/裸表格；全站术语统一（如统一使用“提供商”，不混用“渠道/提供方/供应商”）；管理 API 的前端类型从后端 OpenAPI / Schema 自动生成。
- 服务管理遵循现有 Service Desk 契约，不注册全局命令，不为 Ferry 建立另一套桌面或托盘产品。

## 实现方式

先检查现有模块及其所有者，保持协议、供应商、客户端集成、观测和生命周期职责清楚。不要为了支持四种协议建立每对协议各自维护的转换副本，也不要把供应商差异散落在通用流程中。

参考 Inkwell、Lite 和上游时，核实代码的真实行为与支持边界。选择性复用成熟实现，保留适用的许可证和版权声明。不得未经授权改动参考仓库、现有客户端配置或真实服务。

## 工具链

Windows 11，使用 PowerShell 7。建立项目时以 `E:/Projects/agent-workspace/machine-rebuild/tooling-versions.json` 为版本依据，并将采用版本记录到项目配置和锁文件；不能仅因为某版本已安装就选用它。

- Python 使用 uv、项目虚拟环境、Ruff 和 Pyright；不全局安装包。建立配置时采用共享 Ruff/Pyright 基线，不用无依据的 Any、cast 或 suppression 掩盖类型问题。
- 前端继承共享 Node、pnpm、ESLint 和 Prettier 基线；本项目采用 TypeScript + React + Vite、Radix Themes、Lucide、React Router、React Query 与 openapi-typescript。保持共享 UI 与后端 Schema 类型生成边界，具体命令及依赖选择见 [前端开发](docs/frontend.md)，不默认迁入旧前端依赖。
- 工具配置参考 `machine-rebuild` 中对应共享配置。Lint/格式工具使用精确开发依赖，维护锁文件。
- 普通开发遵守项目已采用的版本和命令；添加依赖前检查现有清单。大型框架、模型权重和数据集下载需明确批准。

## 验证与协作

代码变更后运行相关 lint，格式化受影响文件并检查 diff；不混入无关全仓格式化。验证规模与改动风险相称，报告实际执行的检查及尚未验证的使用流程。

未经用户批准，不新增或修改测试。需要测试时说明要覆盖的具体行为及原因。保留其他协作者的修改，不因用户提出问题或要求解释就自动回退现有工作。

如环境提供相关技能：PowerShell 脚本和进程操作使用 powershell-safe-invocation；Git/gh 写操作使用 git-safe-workflow；适合独立委派的工作使用 delegation-router；文档和实质性说明使用 writing-fidelity。委派需划定范围，子代理未经授权不得递归委派。

## 文件与交付

临时文件放在仓库根 `.tmp/`，名称使用 `YYYYMMDD-任务名`；值得短期保留的调查资料放在 `.tmp/keep/`。正式决策、文档和可复用实现放在正常项目目录，不留在临时目录。

文档以当前有效决定和实现为准，不记录无用的讨论流水，不手动硬换行。凭据、授权令牌、原始聊天记录和真实运行数据不进入 Git。

本仓库配置了双远端，`origin` (GitHub) 为公开主仓库，`gitea` 为私有NAS的备份仓库。用户要求推送时，默认同时推送到两个远端。
