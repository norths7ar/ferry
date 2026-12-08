import type { components } from "../../api/schema";

type Model = components["schemas"]["ModelView"];
type Provider = components["schemas"]["ProviderView"];

export type ModelChoice = { id: string; name: string; providerName: string };

export function availableModels(models: Model[], providers: Provider[]): ModelChoice[] {
  const providerNames = new Map(providers.map((provider) => [provider.id, provider.name]));
  return models
    .filter(
      (model) =>
        model.visible &&
        model.input_modalities.includes("text") &&
        providerNames.has(model.provider_id),
    )
    .sort(
      (left, right) =>
        right.priority - left.priority || left.route_id.localeCompare(right.route_id),
    )
    .map((model) => ({
      id: model.route_id,
      name: model.display_name,
      providerName: providerNames.get(model.provider_id) ?? model.provider_id,
    }));
}
