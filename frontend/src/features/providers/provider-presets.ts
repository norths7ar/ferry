import type { Provider, Preset } from "./types";

const kinds: Provider["kind"][] = [
  "openai",
  "chatgpt",
  "deepseek",
  "mimo",
  "opencode-zen",
  "opencode-go",
  "google-ai-studio",
  "custom",
];

export const MEANINGFUL_VARIANTS = new Set<string>(["deepseek", "mimo", "opencode-go"]);

const PRESET_DISPLAY_NAMES: Record<string, string> = {
  openai: "OpenAI",
  chatgpt: "ChatGPT 订阅",
  deepseek: "DeepSeek",
  mimo: "MiMo",
  "opencode-zen": "OpenCode Zen",
  "opencode-go": "OpenCode Go",
  "google-ai-studio": "Google AI Studio",
  custom: "自定义兼容端点",
};

export function presetLabel(id: string, fallback: string): string {
  return PRESET_DISPLAY_NAMES[id] ?? fallback;
}

export function visibleDestinations(preset: Preset): Preset["destinations"] {
  if (preset.id === "deepseek") {
    return preset.destinations
      .filter((item) => item.id !== "api-v1")
      .map((item) => ({
        ...item,
        name: item.id === "anthropic" ? "Anthropic 协议" : "OpenAI 协议",
      }));
  }
  if (preset.id === "mimo") {
    return preset.destinations.map((item) => ({
      ...item,
      name:
        item.id === "api"
          ? "标准 · OpenAI"
          : item.id === "anthropic"
            ? "标准 · Anthropic"
            : item.id === "token-plan"
              ? "Token Plan · OpenAI"
              : "Token Plan · Anthropic",
    }));
  }
  if (preset.id === "opencode-go") {
    return preset.destinations.map((item) => ({
      ...item,
      name: item.id === "inference" ? "Inference 入口" : "Zen Go 入口",
    }));
  }
  return preset.destinations;
}

export const isKind = (value: string): value is Provider["kind"] =>
  kinds.some((kind) => kind === value);
