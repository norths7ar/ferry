import type { components } from "../api/schema";

export type Metadata = components["schemas"]["MetadataInput"];
export type MetadataField = components["schemas"]["MetadataField"];

export const modelIdLabel = "模型 ID";

export const fieldNames = {
  display_name: "显示名称",
  context_length: "上下文长度",
  max_input_tokens: "最大输入",
  max_output_tokens: "最大输出",
  codex_context_window: "Codex 默认上下文",
  codex_max_context_window: "Codex 最大上下文",
  input_modalities: "输入模态",
  supports_reasoning: "推理能力",
  reasoning_levels: "推理档位",
  priority: "排序优先级",
  visible: "向客户端展示",
  protocol: "出站协议覆盖",
} satisfies Record<MetadataField, string>;

export const sourceLabels = {
  manual: "手动",
  discovered: "上游发现",
  openai: "OpenAI API",
  models_dev: "models.dev",
  codex: "Codex 目录",
  static: "静态补充",
  default: "默认",
  unlisted: "上游未列出",
  directory: "目录规则",
} satisfies Record<components["schemas"]["FieldSource"], string>;
