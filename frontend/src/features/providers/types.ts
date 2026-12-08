import type { components } from "../../api/schema";

export type Provider = components["schemas"]["ProviderView"];
export type Preset = components["schemas"]["PresetView"];
export type Model = components["schemas"]["ModelView"];
export type ChatGPTStatus = components["schemas"]["ChatGPTStatus"];
export type LoginMethod = NonNullable<components["schemas"]["LoginRequest"]["method"]>;
