import type { Provider } from "./types";

type Protocol = Provider["protocol"];

export const protocols: Record<Protocol, string> = {
  "openai-chat": "OpenAI Chat Completions",
  "openai-responses": "OpenAI Responses",
  anthropic: "Anthropic Messages",
  "google-genai": "Google GenAI",
};

export const isProtocol = (value: string): value is Protocol => Object.hasOwn(protocols, value);
