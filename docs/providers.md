# 提供商、认证与模型目录

本文描述提供商、认证与目录领域接口。以下接口由同一后端事件循环调用，不读取或修改 Codex、DSH 的配置与登录文件。生成入口与兼容边界见 [协议支持](protocols.md)，HTTP 管理契约见 [管理 API](management-api.md)；管理网页通过这些接口提供连接维护、订阅直达授权和模型目录操作，开发与部署见 [前端开发](frontend.md)。

## 预设与连接

`backend.providers.PRESETS` 描述提供商及目的地址。`create_provider(id, kind, destination_id=..., base_url=..., protocol=...)` 返回无凭据的 `ProviderRecord`，调用 `storage.providers.save(record)` 持久化。可以分别建立多个 API 连接，ChatGPT 当前只允许一个订阅连接和一个账号。

| kind | 目的地址变体 | 默认协议 |
| --- | --- | --- |
| `openai` | `api` 为 `https://api.openai.com/v1`；另支持 `api-root` | `openai-responses` |
| `chatgpt` | `codex` 为 `https://chatgpt.com/backend-api/codex` | 固定 `openai-responses` |
| `deepseek` | `api`、`api-v1`、`anthropic` | 前两者 `openai-chat`，后者 `anthropic` |
| `mimo` | `api`、`anthropic`、`token-plan`、`token-plan-anthropic` | API/token-plan 为 `openai-chat`，Anthropic 变体为 `anthropic` |
| `opencode-zen` | `zen` 为 `https://opencode.ai/zen/v1` | `openai-chat` |
| `opencode-go` | `go` 为 `https://opencode.ai/zen/go/v1`；`inference` 为 `https://opencode.ai/inference/go/v1` | `openai-chat` |
| `google-ai-studio` | `api` 为 `https://generativelanguage.googleapis.com/v1beta` | 固定 `google-genai` |
| `custom` | 显式提供 base_url 与 protocol | 四种出站协议均可选 |

MiMo 的 token-plan 域名为 `token-plan-cn.xiaomimimo.com`，其他 MiMo 变体使用 `api.xiaomimimo.com`。DeepSeek 所列变体都从源站 `/models` 发现模型，MiMo 从对应源站 `/v1/models` 发现，两者发现认证均为 Bearer，与生成协议选择分开处理。预设和生成协议适配已实现，真实提供商调用仍需分别联调验收。

## 出站 HTTP 与 API Key

lifespan 创建共享标准 `httpx.AsyncClient(timeout=30, follow_redirects=False, trust_env=True)`，供 OAuth 和 `OutboundHTTP` 使用。HTTPX 读取标准代理环境变量及 `NO_PROXY`，DNS 使用正常 OS 解析；没有 PinnedBackend、IP 地址固定、私网过滤或 Fake-IP 过滤。Clash TUN 的地址映射和本地兼容端点不会被 Ferry 的地址校验拒绝。[HTTPX 环境变量说明](https://www.python-httpx.org/environment_variables/)定义了代理环境行为。

基础地址必须为带主机名的 HTTP(S) URL，不能包含 `user:pass@`。普通 base_url 的合法 query 会保留并与分页参数合并，但认证材料应交给凭据仓储，不写入 URL。每个请求显式禁用自动重定向；订阅认证额外限制在固定 ChatGPT 目的地址下，不能将令牌发送到任意端点。

`OutboundHTTP.set_api_key(provider, key)` 把 Key 写入 `Storage.credentials` 的 `api_key` 项；传 None 删除。标准预设要求 Key，自定义端点允许不设 Key。OpenAI 兼容使用 `Authorization: Bearer`，Anthropic 使用 `x-api-key` 和 `anthropic-version: 2023-06-01`，Google 使用 `x-goog-api-key`。DeepSeek/MiMo 发现使用前述 Bearer 特例。没有新增自定义请求头或凭据环境变量配置层。

`OutboundHTTP.request(provider, method, url, ...)` 仅提供领域内部的带认证 HTTP 请求，不执行模型选择、协议转换或自动换模型。订阅收到 401 时，使用被拒绝的 access token 和预期账号标识请求一次带锁刷新，然后重试一次；其他失败不自动重放。

## ChatGPT 单账号生命周期

`ChatGPTAuth(storage, client)` 由 lifespan 持有，使用 Ferry 自己的 OAuth 流程和 DPAPI 数据，不借用 Codex 登录。

- `await start(provider_id)` 创建 PKCE 浏览器授权，返回一次性的 `LoginPrompt`；默认不打开浏览器，可显式传 `open_browser=True`。回调 URI 为 `http://localhost:1455/auth/callback`，在可用的 IPv4/IPv6 回环地址监听。回调端口不可用时仍可取得授权 URL，并通过 `submit(callback_url)` 手动提交完整回调。state、回调地址和授权码均校验，不记录回调 URL。
- `await start(provider_id, device=True)` 返回设备验证 URL 和用户码，并在后台轮询设备授权。403/404 继续等待，按服务端间隔轮询；设备流程最长 15 分钟，浏览器等待回调最长 5 分钟。
- `status(provider_id)` 返回登录、流程、到期及 `needs_reauth` 等状态，不返回 access token、refresh token、installation ID、设备码或授权/回调 URL。`LoginPrompt` 仅用于当前交互，不应作为普通状态记录或日志保存。
- `await cancel()` 取消正在进行的授权，不删除已保存的账号。`await logout(provider_id)` 取消流程并删除 OAuth 凭据，保留本地安装标识。重新授权可传 `reauth_account_id`，要求仍为选定账号。
- `await token(provider_id)` 在接近到期时刷新；并发请求共享锁，已经被另一个请求刷新的令牌不会因旧 401 重复刷新。刷新保持账号绑定；终态授权错误标记 `needs_reauth`，网络或临时服务错误保留凭据以便之后重试。登出和关闭使迟到响应失效，不允许恢复已撤销的登录。
- `await close()` 停止授权活动，HTTP 客户端由 lifespan 统一关闭。

私有凭据项 `chatgpt.oauth` 保存账号标识、access/refresh token、到期时间、generation、installation ID 与 `needs_reauth`；`chatgpt.installation` 单独保存本地 UUID，以便同一连接登出后重新登录仍使用相同安装标识。两项都通过 `Storage.credentials` 进行当前 Windows 用户 DPAPI 加密。删除整个提供商会级联删除这些项。

订阅请求和目录请求都附带 Bearer、`ChatGPT-Account-Id`、`x-codex-installation-id` 与 `originator: codex_cli_rs`。不创建多账号池，也不在登录时额外发送生成请求做能力验证。

## 模型发现与元数据合并

`ModelDiscovery(outbound, client_version="0.159.0")` 使用参考实现的订阅目录客户端版本默认值；调用方可显式调整，它不代表或读取本机 Codex 版本。`discover(provider)` 返回类型化 `DiscoveredModel` 列表：

- OpenAI 兼容读取 `data`。
- Anthropic 按 `has_more`、`last_id`、`after_id` 完整分页。
- ChatGPT 请求 `/models?client_version=...`，读取 `models` 的 slug/display_name，过滤 `supported_in_api: false` 和 `visibility: "hide"`，提取实际报告的上下文、输入模态及 reasoning 档位。
- Google 按 `nextPageToken`/`pageToken` 分页，剥离 `models/` 前缀，只保留支持 `generateContent` 的模型，使用 `inputTokenLimit` 作为输入上下文元数据。不从单个 thinking 布尔值推测 reasoning 档位。[Google 模型资源文档](https://aistudio.google.com/api-reference/models)说明了这些字段。

错误响应、非法目录与不前进的分页会报告失败，不以空目录冒充成功。`ModelCatalog(storage, discovery, models_dev).refresh(provider_id)` 等全部分页成功后才原子保存到 `Storage.models`，同一提供商的刷新串行执行。

刷新目录时，`ModelsDevCache` 会加载并按 14 天过期策略尽力更新 `data/models-dev-cache.json`（来源于 `https://models.dev/api.json`；拉取失败时优雅回退，不阻断上游目录发现）。匹配结果作为低优基线与上游发现字段合并后写入 `discovered` 层（不污染用户手工维护的 `static` 层，确保上游下架的模型仍会自动隐藏）：同提供商直接匹配时补充显示名、上下文长度、输入模态及单模型级 `provider.npm` 协议映射（用于 OpenCode Zen / Go 等多协议聚合连接）；跨提供商回退仅在无歧义时补充上下文或模态，绝不推断协议；不接管 `max_output_tokens`。

`model_sources` 表分别保存手动、发现和静态元数据，最终 `models` 表保存合并结果（含可选单模型 `protocol` 覆盖列）。字段优先级为 **手动 > 上游发现 > models.dev 补全 / 静态 > 默认**；上游省略某字段不清除已保存的值。元数据只用于路由目录、单模型协议选择与能力展示，不覆盖生成参数。

内部维护接口：

```python
from backend.storage import MetadataPatch

# 给一个已有路由补充经确认的静态信息。
storage.models.set_static(route_id, MetadataPatch(input_modalities=("text", "image")))
# 显式手动覆盖；空 tuple、False、0 和 context_length=None 都保留其意图。
storage.models.set_manual(route_id, MetadataPatch(reasoning_levels=(), visible=False))
# 清除手动覆盖后，重新使用发现/静态来源。
storage.models.clear_overrides(route_id, fields=("reasoning_levels",))
```

`add_static(provider_id, native_model_id, patch)` 可添加发现接口未列出的静态模型，`sources(route_id)` 可检查来源。阶段 1 的 `models.save(record)` 继续表示完整手动元数据写入。已有路由不变，新路由使用分别转义的提供商 ID 与原生模型 ID 组成；遇到手工路由冲突则整体回滚并报告，不覆盖其他路由。

纯发现条目从完整目录中消失时隐藏但不删除，重现后恢复；手动或静态维护的条目保留。当前不内置按模型家族名称推测能力的表：默认输入模态为 text、可见、优先级 0、上下文未知、reasoning 档位为空；这些默认值不构成上游能力已验证的声明。准确的静态补充由上述来源接口持久维护。

## 验证范围

使用隔离 SQLite/DPAPI 和 MockTransport 验证预设及变体、四类发现、分页、过滤、合法 query 保留、Google 请求头认证、无 Key 本地端点、禁用重定向、Fake-IP/私网地址通过校验、订阅 401 与并发刷新。另验证浏览器 PKCE/回环回调/手动兜底、设备授权、取消与登出、终态和临时刷新失败，以及 schema v1→v2、元数据来源合并和事务回滚。

这些验证没有使用真实 ChatGPT 账号或真实 API Key，未验收实际提供商在线授权、模型目录返回内容或 Clash TUN 网络连接；不将 MockTransport 通过视为真实上游验收。
