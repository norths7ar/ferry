import { Globe } from "lucide-react";

const PROVIDER_ICON_SRC: Record<string, { src: string; invertInDark?: boolean }> = {
  openai: { src: "/provider-icons/openai.svg" },
  chatgpt: { src: "/provider-icons/openai.svg" },
  deepseek: { src: "/provider-icons/deepseek-color.svg" },
  mimo: { src: "/provider-icons/xiaomi-color.svg" },
  "opencode-zen": { src: "/provider-icons/opencode.svg", invertInDark: true },
  "opencode-go": { src: "/provider-icons/opencode.svg", invertInDark: true },
  "google-ai-studio": { src: "/provider-icons/gemini-color.svg" },
};

const CLIENT_ICON_SRC: Record<"codex" | "dsh", string> = {
  codex: "/provider-icons/openai.svg",
  dsh: "/provider-icons/deepseek-harness.svg",
};

export function ProviderIcon({ kind, size = 18 }: { kind: string; size?: number }) {
  const asset = PROVIDER_ICON_SRC[kind];
  if (!asset) {
    return <Globe size={size} strokeWidth={1.7} aria-hidden="true" className="brand-svg" />;
  }
  return (
    <img
      src={asset.src}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      className={`brand-img${asset.invertInDark ? " invert-dark" : ""}`}
    />
  );
}

export function ClientIcon({ client, size = 18 }: { client: "codex" | "dsh"; size?: number }) {
  return (
    <img
      src={CLIENT_ICON_SRC[client]}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      className="brand-img"
    />
  );
}
