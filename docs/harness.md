# Codex 与 DSH 接入

阶段 5 提供独立 Codex、DSH adapter，以及状态、预览、应用和恢复管理接口。它们只投影 Ferry 模型目录与连接设置，不启动客户端，不改变客户端登录，不建立网关生成策略。停止 Ferry 与恢复客户端配置是两个独立操作；状态分别报告配置是否接入、托管/可恢复状态和 `gateway_ready`。

## 目标目录与操作流程

每次调用可显式传入 `target_dir`，表示客户端配置根目录。省略时，Codex 使用 `CODEX_HOME` 或 `~/.codex`，DSH 使用 `DSH_HOME` 或 `~/.dsh`。默认路径仅在调用 Harness 接口时构造，应用启动和离线 Schema 导出不会扫描客户端目录。实际开发验证全部使用 `.tmp/` 显式隔离路径，未读取真实客户端配置。

推荐流程：读取状态 → 提交预览 → 展示文件与字段摘要 → 将返回的 `revision` 一并提交应用。revision 绑定预览涉及文件的当前内容及拟写入内容；文件、目录投影或参数变化时拒绝旧预览。也支持不带 revision 的直接应用，此时会重新解析并检查所有托管字段。预览仅读取，不建立目录、锁文件、恢复记录或客户端配置。

| 方法与路径 | 请求要点 | 返回 |
| --- | --- | --- |
| `GET /api/harness/codex`、`GET /api/harness/dsh` | query `target_dir` 可选 | 配置路径、configured、managed、recoverable、drift、conflict、原因、gateway_ready，以及 Codex 当前根配置的 model / default_subagent_model |
| `POST /api/harness/codex/preview` | target_dir、operation（apply/restore）、apply 时的 options | revision 与逐文件摘要 |
| `POST /api/harness/dsh/preview` | target_dir、operation（默认 apply） | revision 与逐文件摘要 |
| `POST /api/harness/codex/apply` | target_dir、options、可选 revision | changed 与最终状态 |
| `POST /api/harness/dsh/apply` | target_dir、可选 revision | changed 与最终状态 |
| `POST /api/harness/codex/restore`、`POST /api/harness/dsh/restore` | target_dir、可选恢复预览 revision | changed 与最终状态 |

预览的 files 列出 path、create/update/delete/unchanged，以及字段级 set/remove 摘要。摘要只含 Ferry 即将写入的安全值、模型候选或角色选择，不返回客户端原始配置、原值 diff、其他 provider 凭据或恢复快照。恢复摘要中的 remove 表示撤销托管，不意味着原先存在的字段一定删除；原值会从受保护记录恢复。

错误沿用管理 API 的结构化格式、同源写保护与 `Cache-Control: no-store`。损坏文件、托管字段漂移、同名未托管片段、锁占用或旧预览返回明确的 409 code，不覆盖后重试。状态检查可返回 conflict 及原因；DSH 当前配置存储损坏或改变，不一定妨碍按已记录路径恢复旧存储。

## Codex 所有权

Codex 的 options 要求显式选择 `model`，值为可见、文本兼容的 Ferry `route_id`。可另行选择 `default_subagent_model` 和 `roles: [{name, model, description}]`；候选展示、默认 subagent 模型和角色配置相互独立，不自动选取最高优先级候选作为默认，也不自动启用或改变用户的 Agent 并发/深度开关。网页只提供主模型和默认子代理模型选择，不再创建命名角色。API 省略 `roles` 或传入 `null` 时保留已有 Ferry 角色字段、生成文件及恢复记录；显式传入列表时更新角色集合，`[]` 撤销已有 Ferry 角色投影。非 Ferry 角色始终不被接管。

状态接口仅额外返回 Codex 根配置中的 `model` 和 `agents.default_subagent_model` 字符串，缺失时为 `null`，不返回其他配置内容或凭据。它们用于展示当前选择，不代表客户端 profile 覆盖后的有效配置，也不表示模型仍在 Ferry 目录中。DeepSeek Harness 的这两个状态字段为 `null`。

`default_subagent_model` 省略时保留当前值及其既有归属，不接管客户端原有设置，也不重新校验未编辑的值是否存在于 Ferry 目录。显式模型字符串才会校验并托管该字段；显式 `null` 撤销 Ferry 对该字段的投影并恢复客户端原设置。网页未修改默认子代理选择时省略该字段，选择“使用客户端原设置”时发送 `null`。

托管内容包括：

- `config.toml` 的 `model`、`model_provider`、`model_catalog_json`；`model_providers.ferry` 下的名称、`http://<host>:<port>/v1`、`wire_api="responses"` 和 `requires_openai_auth=false`。
- 独立 `ferry-models.json` 模型目录；原有目录指针可恢复，原目录文件不读取或修改。
- 显式选择时的 `agents.default_subagent_model`。
- 显式角色的 `agents.<name>.config_file`、description，以及 `ferry-role-<name>.toml` 中的 model/provider。已有非 Ferry 角色不被接管，也不读取其角色文件。

不会访问 `auth.json`、模型缓存或客户端登录凭据。其他 provider、角色、配置项和注释保留；激活的 profile 若覆盖路由设置，会明确拒绝写入失效的根配置。Ferry 专属生成文件若已被外部改动，会拒绝覆盖或删除。

目录从有效提供商连接及可见、文本兼容模型生成，按 Ferry priority 降序和 route_id 排序；转换为 Codex 的顺序优先级，不截断为 16 或 5 个。context 与输入模态来自已有元数据，不猜上下文长度；reasoning 候选只取模型已声明且 Codex 可表达的 none/minimal/low/medium/high/xhigh，不将 max/auto 等偷偷映射成其他档位，不写默认或强制 effort。目录不声明未实现的内建搜索、自定义 apply_patch、reasoning summary 参数或 WebSocket 能力。Codex 目录必填的工具输出截断格式使用 `tokens/10000`，不用于网关请求预算或生成长度限制。

配置字段核对了 [Codex 官方配置 Schema](https://developers.openai.com/codex/config-schema.json)，目录结构参考 [Codex ModelInfo 源码](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/openai_models.rs)。客户端版本仍决定实际候选显示和运行行为；这里不将当前版本 UI 上限变为 Ferry 产品限制。

## DSH 所有权

DSH 优先使用 `profiles/desktop/cordis.patch.yml`：根结构为 loader 列表，托管唯一 `id: llm-pi-ai` 行的 `config.providers.ferry`。没有桌面 profile 时使用旧版 `settings.yaml` 的 `llm-pi-ai.providers.ferry`。若 desktop/package.json 已存在但 patch 文件缺失，拒绝写回已经被替代的旧存储，提示先建立合法的空列表文件。

Ferry provider 片段包含 displayName、openai-responses API、baseURL 与模型列表；不写默认模型，不添加旧 OpenCodex 的路由识别认证头。模型列出 route_id、展示名、已知 text/image 模态、上下文和可表达 reasoning 档位。其他 loader、provider、默认模型、注释、引号与外部修改保持独立；托管路径上的 anchor/merge 或多重 llm-pi-ai 选择歧义会报错，避免修改共享别名对象。

应用和恢复遵守 DSH proper-lockfile 的目录锁：桌面 profile 使用 package.json.lock，旧版使用 settings.yaml.lock。DSH 迁移到新存储后，旧存储的恢复仍按快照路径进行，不因当前新存储缺失或损坏而覆盖其他文件。

## 恢复与失败处理

恢复记录按客户端和规范目标路径标识，使用现有 `Storage.harness` 存储；配置原文、应用结果与写前记录均由当前 Windows 用户 DPAPI 加密，不新增 SQLite schema。丢失数据库或无法以原 Windows 用户解密时，不会凭同名 Ferry 配置猜测其所有权。

每次修改前核对托管字段/片段。无关字段的外部修改可保留，托管字段被手动修改则拒绝破坏性覆盖。再次应用会重新计算可恢复基线，保留此前的外部修改；可选字段解除托管后若被用户修改，再次取得所有权时记录新的原值。恢复只撤销当前仍托管的字段，保留无关编辑；没有外部修改时可精确恢复原始文本、BOM 和换行。最初不存在的生成文件在恢复后删除。

应用先保存受保护的 pending 写前记录，再逐文件以同目录原子替换写入；每次写前重新核对内容，避免覆盖预览后的外部修改。正常写入失败会回滚本次已写文件；回滚也失败时保留恢复记录并返回 recovery_required。中断后调用恢复，会先撤销这一次未完成操作，回到操作前状态；若此前已有正常接入，最终状态仍显示 managed，此时再次预览/恢复才完全撤销原接入。遇到中断后又被外部修改的文件，会报告 recovery_conflict，保留记录而不强行覆盖。

当前仅支持 UTF-8 配置；损坏 TOML/YAML、非普通文件、符号链接/junction 和超出 16 MiB 的单配置文件明确拒绝。恢复记录不用于全目录备份或客户端认证迁移。配置成功不表示网关或上游可用，也不意味着已经完成真实客户端请求验收。

## 验证范围

隔离验证覆盖两类 DSH 存储、Codex 多于 16 个候选、预览零写入、首次/幂等应用、注释与外部编辑保留、托管冲突、字段释放后重新接管、精确恢复、多文件失败回滚、回滚失败后恢复、DSH writer lock、DPAPI 与公开 DTO 脱敏。管理 API 和离线 OpenAPI 已验证；导出时禁用 home、配置文件、SQLite 和网络读取仍可得到确定性 Schema。

没有新增永久测试，没有读取或修改真实 Codex/DSH 配置，没有启动真实客户端验证调用。网页已提供独立 Codex/DSH 面板和预览后应用、预览后恢复流程；真实接入仍需用户明确授权后另行联调。
