# 对话生成协议

客户端按自己使用的协议选择入口，Ferry 根据请求中的 `model` 决定上游连接和协议。比如，使用 Responses 的客户端可以调用 Google 模型，仍按 Responses 格式发送请求、接收事件和续聊。

## 选择模型和入口

建议直接把 `GET /v1/models` 返回的 `id` 填入 `model`。这个路由 ID 能区分不同连接下的同名模型。也可以使用原生模型 ID，但若匹配多个路由会返回 400，找不到则返回 404。隐藏只影响目录展示，知道路由 ID 的客户端仍可调用该模型。

| 客户端 POST 入口 | 上游 Chat Completions | 上游 Responses | 上游 Messages | 上游 Google GenAI |
| --- | --- | --- | --- | --- |
| `/v1/chat/completions` | 原生 | 转换 | 转换 | 转换 |
| `/v1/responses` | 转换 | 原生 | 转换 | 转换 |
| `/v1/messages` | 转换 | 转换 | 原生 | 转换 |

所有组合均支持普通响应和 SSE 流式响应。以上路径也可省略 `/v1`。Google GenAI 仅作为上游。模型默认继承提供商协议；聚合端点下的不同模型可以分别指定协议。ChatGPT 订阅固定使用 Responses。

**原生转发**保留协议特有的请求和响应字段，由上游判断是否支持。若依赖内建工具、结构化输出等特性，优先选择与上游相同的入口。

**跨协议转换**支持下列对话语义。遇到目标协议无法表达的请求会报错，Ferry 不会为完成请求而降低推理档位或更换模型。即使协议允许某项能力，具体型号也可能不支持。

## 跨协议兼容范围

| 能力 | 可用范围和限制 |
| --- | --- |
| 多轮对话 | 支持文本消息与系统指令。转到 Anthropic 或 Google 时，系统指令必须是文本。 |
| 图片 | 仅限用户消息中的 HTTP(S) URL 或 base64 图片。远程 URL 需上游可访问；Anthropic 和 Google 无法保留除 `auto` 以外的 `detail`。 |
| 函数工具 | 支持普通函数声明、调用和文本结果。转到 Anthropic 或 Google 时，参数必须能解析为 JSON 对象，不能要求 `strict=true`。Google 工具结果需要前文的调用名称。 |
| 工具选择 | 支持自动选择、禁用、强制调用或指定函数。OpenAI 与 Anthropic 可转换并行调用开关，Google 不支持显式控制。Anthropic 工具结果的 `is_error` 可转到 Google，OpenAI 没有等价标志。 |
| 采样和停止 | 保留 `temperature` 与 `top_p`。停止序列可转到 Chat Completions、Messages 或 Google，不能转到 Responses。 |
| 输出长度 | 只指定一个长度上限。转到 Anthropic 时若未指定，Ferry 为必填的 `max_tokens` 补 1,024；若有数值推理预算，再加上该预算。显式上限保持原值。 |

一次请求只支持一个候选结果。结构化输出、日志概率、音频、文件引用、缓存资源、后台生成、内建搜索等非函数工具，以及 Responses 的推理摘要配置均不在转换范围内。模型目录描述的是上游能力，例如模型支持 PDF 输入，也不意味着 PDF 能跨协议传递。

### 推理强度

固定档位只在目标协议有对应值时传递。数值预算衡量的是 token 数，不能据此推断一个等价档位。

| 上游协议 | 可表达的推理意图 |
| --- | --- |
| OpenAI Chat Completions / Responses | `none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max` |
| Anthropic Messages | `none` 关闭推理；`low`、`medium`、`high`、`max` 使用自适应推理 |
| Google GenAI | `minimal`、`low`、`medium`、`high`；也可接收 Anthropic 的 `thinking.budget_tokens` |

可见的推理文本和摘要可以转换。若结果只有签名或加密状态，Ferry 会报告无法转换。回传带签名的 Google 工具调用时，保留原调用 ID、函数名和参数，并使用同一目标和账号，否则 Ferry 无法安全地恢复签名。

### ChatGPT 订阅的额外限制

即使客户端使用原生 Responses，订阅也要求纯文本指令，不接受显式输出长度、`temperature`、`top_p` 或后台生成。Ferry 始终向订阅端发送流式请求，非流式客户端会在生成结束后一次收到结果。不要直接传递 Codex 的 `x-codex-turn-state`；续聊使用下述响应 ID。

## Responses 续聊

将上一次成功响应的 `id` 作为下一次请求的 `previous_response_id`，只发送新增输入。Ferry 在本机展开历史输入和输出，因此上游即使不提供会话存储也可以续聊。上轮顶层 `instructions` 不会自动继承，需要沿用时请再次发送。

客户端指定 `store=false` 时，Ferry 不为本轮建立续聊记录。订阅端要求的 `store=false` 只约束发往上游的请求，不影响客户端对本地续聊的选择。

续聊历史只在内存中保留，写入后最长有效 30 分钟，容量不足时可能提前淘汰，服务重启后失效。历史绑定提供商连接、模型、协议、端点和认证身份。更换 API Key 或切换订阅账号后，原 ID 无法沿用。收到 `404 continuation_not_found` 时，请重新提交所需的对话上下文。

## 流式失败与用量

跨协议流已经开始后，即使 HTTP 状态为 200，仍需检查协议终态。上游报错、输出无法转换或缺少终态时，Ferry 会发出错误事件。输出开始后不会自动重试，客户端断开会取消上游请求。

用量以上游报告为准。流式累计值不会重复相加，未报告的用量保持未知。
