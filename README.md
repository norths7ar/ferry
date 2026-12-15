# Ferry

Ferry 是运行在 Windows 本机的个人模型网关。你可以把多个提供商的凭据交给 Ferry 管理，让 Codex、DeepSeek Harness（DSH）和其他客户端通过一个本地地址使用它们。客户端选择模型和推理强度，Ferry 负责认证和必要的协议转换。

支持 OpenAI API、ChatGPT 订阅、DeepSeek、MiMo、OpenCode Zen / Go、Google AI Studio 和自定义兼容端点。客户端可使用 OpenAI Chat Completions、OpenAI Responses 或 Anthropic Messages；上游还支持 Google GenAI。工具调用、图片输入和续聊的兼容范围见[协议支持](docs/protocols.md)。

## 从源码启动

在 Windows 11 上准备好 Git、uv 0.13.14 或更高版本、常规版 CPython 3.15.2、Node.js 和 pnpm。前端版本要求见 [package.json](frontend/package.json)。首次同步时，uv 会按锁文件从 GitHub 获取 `local-service`。在 Ferry 根目录用 PowerShell 执行：

```powershell
uv sync --locked
Push-Location frontend
pnpm install --frozen-lockfile
pnpm build
Pop-Location
uv run --locked python -m service start
```

打开 [Ferry 管理网页](http://127.0.0.1:18081)。网页和网关共用一个端口。未构建网页时仍可使用 API；如果在服务启动后才构建网页，请重启服务。

## 接入第一个模型

1. 在「提供商与模型」添加连接。使用 API Key 时，保存后会自动拉取模型。使用 ChatGPT 订阅时，在 Ferry 内单独授权，保留 Codex 原有登录。浏览器不能自动回调时，可粘贴完整回调地址或改用设备码。
2. 在模型目录确认要用的型号。默认只展示可见模型；切换到「全部」可搜索并批量调整。OpenAI 首次发现会按系列推荐，后续刷新保留已有选择，新型号默认隐藏。「恢复推荐」会按当前目录重新计算推荐结果，覆盖手动选择，包括搜索结果以外的型号。
3. 在「客户端接入」预览并应用配置。Codex 需要选择主模型，也可指定默认子代理模型。DSH 会新增或更新 Ferry 提供商，保留原默认模型。调整目录后，重新预览并应用才能更新客户端里的候选列表。

其他 OpenAI 兼容客户端可将基础地址设为 `http://127.0.0.1:18081/v1`，模型名使用 [模型列表](http://127.0.0.1:18081/v1/models) 返回的完整 ID。例如 `xiaomi/mimo-v2.6-pro-ultraspeed` 中，`xiaomi` 指定使用哪个连接。

添加提供商时，Ferry 会建议一个唯一的模型 ID 前缀，例如 `openai`、`openai-2`。修改显示名称不会改变模型 ID。若在「编辑连接」中修改前缀，请同步更新引用该前缀的客户端；由 Ferry 管理的模型目录需要重新预览并应用。

## 服务管理

Ferry 自带后台服务管理命令。在仓库根目录执行 `uv run --locked python -m service status` 查看状态。将 `status` 换成 `start`、`restart` 或 `stop` 即可启动、重启或停止服务。

所有命令都支持 `--host`（监听地址）、`--port`（端口）和 `--data-dir`（数据目录），分别优先于 `FERRY_HOST`、`FERRY_PORT` 和 `FERRY_DATA_DIR`。查询和管理时沿用启动参数。要更换端口或数据目录，先用原参数停止服务，再用新参数启动。

`local-service` 在数据目录下的 `runtime/ferry.instance.json` 记录实例身份。若命令提示归属不符，请核对启动参数和实际进程，保留运行记录以便排查。

## 排障与恢复

- **连接失败**：先检查[本机服务健康状态](http://127.0.0.1:18081/health)。健康检查不会调用上游。服务正常时，在「用量与错误」查看请求结果；启动问题可查看数据目录下的 `logs/`。
- **恢复客户端**：停止 Ferry 后，客户端仍会指向本机。要撤销接入，请在服务运行时从「客户端接入」预览并恢复，再停止服务。若提示配置冲突，先核对在客户端中做过的修改。
- **保留数据**：默认数据目录为仓库根下的 `data/`。凭据和客户端恢复快照由当前 Windows 用户的 DPAPI 保护，仅复制数据库到另一台电脑无法保证解密。删除数据目录前请先恢复客户端。

Ferry 面向本机使用。管理接口可以修改连接和客户端配置，请勿将监听端口直接暴露到不受信任的网络。

## 本地开发

前台调试可用 `uv run --locked python -m backend serve`，加上 `--reload` 可在代码变更后自动重载。按 Ctrl+C 退出。与后台实例并行运行时，用 `--port` 和 `--data-dir` 指定独立端口和数据目录。

后端运行时可在 `frontend/` 执行 `pnpm dev`，开发服务器将 API 请求代理给本机后端。后端使用自定义地址时，通过 `VITE_API_PROXY` 指定代理目标。管理接口变更后执行 `pnpm generate:api`，从后端离线生成 TypeScript 类型。

系统职责见[架构设计](docs/architecture.md)，页面布局与交互取舍见[前端设计](docs/frontend.md)，协议转换和使用限制见[协议支持](docs/protocols.md)。
