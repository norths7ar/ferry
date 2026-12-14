import { queryOptions } from "@tanstack/react-query";
import { api, queryString } from "../../../api/client";
import { modelsQuery } from "../../../api/queries";
import type { components } from "../../../api/schema";
import { fieldNames } from "../../../lib/model-fields";
import type { Model } from "../types";

export function providerModelsQuery(providerId?: string) {
  return queryOptions({
    queryKey: [...modelsQuery.queryKey, providerId ?? "none"],
    queryFn: ({ signal }) =>
      api<Model[]>("/api/models" + queryString({ provider_id: providerId }), { signal }),
    enabled: !!providerId,
  });
}

export function updateModelMetadata(body: components["schemas"]["ManualMetadataInput"]) {
  return api<Model>("/api/models/manual", { method: "PATCH", body });
}

export function updateModelVisibility(body: components["schemas"]["VisibilityInput"]) {
  return api<Model[]>("/api/models/visibility", { method: "POST", body });
}

export function createStaticModel(body: components["schemas"]["StaticModelInput"]) {
  return api<Model[]>("/api/models/static", { method: "POST", body });
}

export function clearModelOverrides(model: Model) {
  return api<Model>("/api/models/clear-overrides", {
    method: "POST",
    body: {
      route_id: model.route_id,
      source: overrideSource(model),
      fields: null,
    } satisfies components["schemas"]["ClearOverridesInput"],
  });
}

export function deleteModel(model: Model) {
  return api<void>("/api/models" + queryString({ route_id: model.route_id }), { method: "DELETE" });
}

function overrideSource(model: Model) {
  return Object.keys(model.sources.manual).length ? "manual" : "static";
}

export function overrideLabel(model: Model) {
  return overrideSource(model) === "manual" ? "手动覆盖" : "静态补充";
}

export function overrideFields(model: Model) {
  const overrides = model.sources[overrideSource(model)];
  return Object.entries(fieldNames)
    .filter(([field]) => Object.hasOwn(overrides, field))
    .map(([, label]) => label)
    .join("、");
}

export function hasOverrides(model: Model) {
  return (
    Object.keys(model.sources.manual).length > 0 || Object.keys(model.sources.static).length > 0
  );
}
