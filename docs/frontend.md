# 前端开发

管理网页位于 `frontend/`，采用顶部三页导航布局，提供提供商与模型（`/`，兼容旧路径 `/providers`、`/catalog` 自动跳转）、客户端接入（`/clients`）、用量与错误（`/usage`）三个页面。前端只调用现有 `/api/...` 与 `/health`，不承担网关生成策略或客户端配置文件操作。

首页选择提供商后，在同一工作区管理其认证和模型目录。ChatGPT 订阅也从“添加提供商”进入，可直接发起浏览器或设备码授权；浏览器回调失败时可手动提交回调地址。顶部持续显示服务连接状态，浅色与深色切换会记住当前浏览器的选择，默认使用浅色。

## 环境与命令

使用共享基线 Node 26.13.1 和 pnpm 12.21.0；ESLint 10.15.0、Prettier 3.10.1 为精确开发依赖，共享配置已复制并按浏览器、Node 脚本和 TypeScript 适配。其余前端依赖是 Ferry 为当前管理任务选择的技术栈，选择依据见 [架构设计](architecture.md)。

`frontend/pnpm-workspace.yaml` 使用项目本地 `nodeLinker: hoisted` 布局，以兼容 Windows 上既定 pnpm 版本的安装行为；不修改全局 pnpm 配置。

TypeScript 采用兼容的 5 系列，具体版本记录在锁文件中：openapi-typescript 7.13 使用 TypeScript 编译器的 `ts.factory` API 并声明 `^5` peer 依赖，typescript-eslint 8.74 要求 TypeScript `<6.1`。这个项目选择使离线类型生成与 lint 共用受支持的编译器版本。

在仓库根先执行 `uv sync --locked`，再进入 `frontend`：

```powershell
pnpm install --frozen-lockfile
pnpm generate:api
pnpm typecheck
pnpm lint
pnpm format:check
pnpm build
```

`pnpm format` 格式化前端源文件。生成后的 API 类型纳入 Git；后端管理 Schema 变更后应重新生成，并运行类型检查，不手工修改生成类型或另建一份 DTO。

`generate:api` 使用 `uv --project .. run --locked python -m backend.openapi` 离线导出管理契约，然后由 openapi-typescript 生成纯 TypeScript 定义。生成不启动服务器，不读取数据库、客户端配置或真实认证信息，也不调用上游网络。

## 本地开发

独立启动 Ferry 后端，然后在 `frontend` 执行 `pnpm dev`。Vite 默认把 `/api` 与 `/health` 代理到 `http://127.0.0.1:18083`，需要其他端口时可设置进程级环境变量：

```powershell
$env:VITE_API_PROXY = 'http://127.0.0.1:18084'
pnpm dev
```

管理 API 写入保持同源校验。前端通过共享 fetch 客户端处理结构化错误，校验消息不回显秘密值；API Key 输入只用于设置，读取只展示配置状态。上游未报告的 token 数量显示为“—”。

客户端接入页面可能读取其所选目标的配置状态。开发验证必须显式选择仓库根 `.tmp/` 内的隔离目标，或使用隔离后端的模拟响应，不得把真实 Codex/DSH 配置用作测试数据。应用和恢复均先预览，输入变化后重新预览；服务停止与客户端配置恢复仍是两个独立操作。

## 生产托管

`pnpm build` 生成 `frontend/dist`。启动或重启 Ferry 后，打开 `http://127.0.0.1:18083` 即可使用网页，页面 URL 可直接打开或刷新。静态资源与管理 API 同源，不需要额外 Web 服务。

托管只在服务创建时发现完整构建后启用；尚未构建时后端接口照常可用。SPA fallback 不接管后端命名空间，缺失的 JS、CSS 等资源返回 404。升级前端后重新构建并重启服务，避免浏览器入口引用已移除的旧资源。

## 验证范围

已通过离线类型生成及确定性检查、TypeScript、ESLint、Prettier、生产构建、后端保留路径与 Vite 同源代理检查。浏览器使用隔离数据库、模拟授权/上游响应和显式临时客户端目录，验证了授权状态与切页保留、提供商增删、模型目录刷新与元数据编辑、Codex/DSH 预览应用恢复、请求筛选分页和未知用量展示。未读取或修改真实客户端配置；真实账号授权及客户端生成调用仍需按实际环境联调。
