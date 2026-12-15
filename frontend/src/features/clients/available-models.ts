import type { components } from "../../api/schema";

type Model = components["schemas"]["ModelView"];
type Provider = components["schemas"]["ProviderView"];

export type ModelChoice = {
  id: string;
  routeId: string;
  name: string;
  providerName: string;
  kind: Provider["kind"];
};

export function availableModels(models: Model[], providers: Provider[]): ModelChoice[] {
  const byId = new Map(providers.map((provider) => [provider.id, provider]));
  return models
    .filter(
      (model) =>
        model.visible && model.input_modalities.includes("text") && byId.has(model.provider_id),
    )
    .sort(
      (left, right) =>
        right.priority - left.priority || left.route_id.localeCompare(right.route_id),
    )
    .map((model) => ({
      id: model.public_id,
      routeId: model.route_id,
      name: model.display_name,
      providerName: byId.get(model.provider_id)?.name ?? model.provider_id,
      kind: byId.get(model.provider_id)?.kind ?? "custom",
    }));
}
