# 生成协议支持

本文记录生成协议层的后端实现。提供商和模型可通过管理网页、[管理 API](management-api.md) 或 `Storage`、认证与目录领域接口配置。协议矩阵已经隔离 MockTransport 验证，不代表真实提供商、Codex 或 DSH 的端到端验收。

## 入口与路由

| 客户端协议 | POST 路径 | 上游路径 |
| --- | --- | --- |
| OpenAI Chat Completions | `/v1/chat/completions`、`/chat/completions` | `chat/completions` |
| OpenAI Responses | `/v1/responses`、`/responses` | `responses` |
| Anthropic Messages | `/v1/messages`、`/messages` | `messages` |
| Google GenAI | 无入站入口 | `models/{model}:generateContent`、`models/{model}:streamGenerateContent?alt=sse` |

`GET /v1/models`（也支持 `/models`）输出 OpenAI 风格模型列表，ID 为可见模型的 `route_id`。生成请求先精确匹配 `route_id`，再匹配唯一的 `native_model_id`；不存在返回 404，同名歧义返回 400。隐藏模型不展示，但仍可显式调用。没有自动换模型或失败 fallback。每个非 ChatGPT 模型可显式覆盖出站 `protocol`（默认继承所属提供商协议），路由、出站路径拼接、鉴权头和续聊绑定均按模型的有效出站协议生效。

| 入站 \ 上游 | Chat | Responses | Anthropic | Google GenAI |
| --- | --- | --- | --- | --- |
| Chat | 原生 | IR | IR | IR |
| Responses | IR | 原生 | IR | IR |
| Anthropic | IR | IR | 原生 | IR |

以上 12 个组合均支持非流式和 SSE。原生路径只替换请求模型、附加认证、处理本地续聊与必要提供商兼容；响应正文和 SSE 字节不经 IR 重建，未知原生字段由上游判断。用量和终态在旁路提取。跨协议先解析统一 IR，再编码目标协议；未知请求字段或不能表达的组合明确报错。

ChatGPT 订阅实际要求 `store=false`、`stream=true` 和文本 `instructions`。非流式 Responses 客户端收到上游终态 response 对象，保留原生字段；其他客户端通过 IR 聚合。系统消息抽取为 instructions，超长 `call_id` 作一致映射。显式输出长度、temperature、top_p 等订阅不支持的参数返回错误，不静默移除。无法验证归属的 `x-codex-turn-state` 请求头或 client_metadata 状态明确拒绝；续聊使用下述 Ferry 句柄。

## 跨协议字段与语义

| 能力 | 入站字段 / 内容 | 映射与限制 |
| --- | --- | --- |
| 多轮文本 | Chat/Anthropic `messages`；Responses 字符串或条目 `input` | system/developer 转目标系统指令；Responses 连续 assistant 内容项归为同一轮次 |
| 系统指令 | `system`、`instructions`、system/developer 消息 | Anthropic/Google 系统指令要求文本 |
| 图片输入 | `image_url`、`input_image`、Anthropic image source | 支持 HTTP(S) URL 和 base64；Google 使用 fileData/inlineData，URL 是否可读取由上游决定；非 auto detail 不能转 Anthropic/Google；只接收用户消息中的图片 |
| 函数工具 | `tools`、`tool_calls`、`function_call`、`tool_use` | 普通函数声明、ID、名称、JSON 参数；Google 工具结果需有前文调用名称；不支持内建搜索等工具 |
| 工具结果 | tool 消息、`function_call_output`、`tool_result` | 跨协议结果内容要求文本；Anthropic is_error 可转 Google，不能转缺少对应标志的 OpenAI 协议 |
| 工具选择 | auto、none、required/any、指定函数 | 语义映射；parallel_tool_calls 可在 OpenAI/Anthropic 间映射，Google 显式并行控制报错；strict=true 不能转 Anthropic/Google |
| 采样 | `temperature`、`top_p` | 保留值，Google 改为 generationConfig 字段；订阅限制见上文 |
| 输出长度 | `max_tokens`、`max_completion_tokens`、`max_output_tokens` | 只接受一个显式长度字段并保留其值；转 Anthropic 未指定时补必填 1024，若有 thinking budget 则补 budget+1024，不截断客户端显式值 |
| 停止序列 | `stop`、`stop_sequences` | 可转 Chat/Anthropic/Google；Responses 无等价字段，报错 |
| Reasoning 意图 | `reasoning_effort`、`reasoning.effort`、Anthropic thinking/output_config | OpenAI 支持 none/minimal/low/medium/high/xhigh；Anthropic adaptive 支持 low/medium/high/max，none→disabled，auto→adaptive；Google thinkingLevel 支持 minimal/low/medium/high。无等价档位报错，不猜测或压低档位 |
| Reasoning budget | Anthropic `thinking.budget_tokens` | 可转 Anthropic/Google 数值预算；不换算成 OpenAI effort，不施加预算策略 |
| Reasoning 内容 | reasoning_content、Responses summary、Anthropic thinking、Google thought | 可见文本单独表示；签名/加密态留在绑定的私有历史中，不转成其他提供商签名。仅不透明、无可见内容的跨协议输出明确报错 |
| 用量 | 各协议 usage / Google usageMetadata | 输入、输出、reasoning、缓存输入分别保留已报告值；未报告为 null，不估算；累计流式快照不重复求和 |

模型显式声明不支持 image 时，在发送前返回 unsupported_modality；没有可靠模态元数据时交由目标模型判断。工具参数从 OpenAI JSON 字符串转 Anthropic/Google 对象时必须为合法 JSON 对象。目标模型是否支持某个协议合法的 effort、工具或图片仍由上游最终校验。

跨协议目前只支持单候选。结构化输出、日志概率、音频、文件引用、缓存资源、后台生成、Responses reasoning summary 配置、引用/注释、非普通函数工具等未实现语义会报错。同协议原生请求不套用这份跨协议字段白名单。带外不透明状态不能仅因路径相同便跨账号恢复。

## 流式、错误与观测

SSE 解析支持任意字节分片、UTF-8、CRLF 和多行 data。工具 ID、名称、参数增量和终态通过统一事件 IR 关联；Anthropic 累计用量与 OpenAI/Google 快照均按已报告值合并。跨协议遇到不支持的输出、上游 error 或缺失终态会输出客户端协议错误，不伪造成功结束。

连接、写入、连接池等待超时分别为 10、30、10 秒；读取空闲超时为 300 秒，不限制整次生成的总时长。客户端在等待响应头、读取非流式正文或接收 SSE 时断开，会取消真实请求并关闭上游流。只有 ChatGPT 的首响应 401 可以在交付正文前刷新一次并重试；不会在输出后重放或切换模型。共享标准 httpx 客户端保持系统代理、OS DNS 和禁用重定向，未加入 Fake-IP、私网或回环过滤。

每次进入执行的请求在结束、失败或取消时写入 `Storage.requests`：提供商、原生模型、状态、耗时、已报告 token 数和错误码。不保存请求正文、响应正文、凭据或异常原始载荷。路由或跨协议语义校验在发起请求前失败时不制造上游用量记录。

## Responses 续聊与签名

完成的 Responses 输出可以用 `previous_response_id` 续聊；Ferry 将历史输入和输出展开给目标上游，不依赖其服务端存储。句柄绑定提供商、原生模型、协议与端点、认证身份（订阅账号或 API Key 指纹）。请求中的当前 instructions 生效，不从上一次自动继承。更换目标或认证身份、过期、容量淘汰、服务重启后返回 continuation_not_found，不无条件重放。

历史只保存在内存中：最多 128 条，写入后 30 分钟有效，总计 16 MiB，超限按最近使用顺序淘汰；单条超限不保存。`store=false` 不保存该响应的续聊历史。仅成功完成的生成可建立句柄，未完成响应不能续接。Google 工具签名另有最多 128 条、30 分钟、4 MiB 的目标绑定缓存；恢复时验证调用 ID、名称和参数，拒绝将已有签名调用改投其他目标。Responses 私有 IR 历史保留必要原始签名，公开输出不夹带其他协议的不透明材料。所有内存状态在关闭时清除。
