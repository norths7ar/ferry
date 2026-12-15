import { api, queryString } from "../../../api/client";
import type { components } from "../../../api/schema";
import { fieldNames, type MetadataField } from "../../../lib/model-fields";
import type { Model } from "../types";

export function updateModelMetadata(body: components["schemas"]["ManualMetadataInput"]) {
  return api<Model>("/api/models/manual", { method: "PATCH", body });
}

export function updateModelVisibility(body: components["schemas"]["VisibilityInput"]) {
  return api<Model[]>("/api/models/visibility", { method: "POST", body });
}

export function createStaticModel(body: components["schemas"]["StaticModelInput"]) {
  return api<Model[]>("/api/models/static", { method: "POST", body });
}

export type ResetTarget = { model: Model; field?: MetadataField };
export function clearModelOverrides({ model, field }: ResetTarget) {
  return api<Model>("/api/models/clear-overrides", {
    method: "POST",
    body: {
      route_id: model.route_id,
      source: overrideSource(model, field),
      fields: resetFields({ model, field }),
    } satisfies components["schemas"]["ClearOverridesInput"],
  });
}

export function deleteModel(model: Model) {
  return api<void>("/api/models" + queryString({ route_id: model.route_id }), { method: "DELETE" });
}

function hasMetadata(properties: object) {
  return Object.keys(properties).some((field) => field !== "visible");
}

function overrideSource(model: Model, field?: MetadataField) {
  if (field) return Object.hasOwn(model.sources.manual, field) ? "manual" : "static";
  return hasMetadata(model.sources.manual) ? "manual" : "static";
}

export function overrideLabel({ model, field }: ResetTarget) {
  return overrideSource(model, field) === "manual" ? "手动覆盖" : "静态补充";
}

function resetFields({ model, field }: ResetTarget): MetadataField[] {
  if (field) return [field];
  const overrides = model.sources[overrideSource(model)];
  return Object.keys(overrides).filter(
    (key): key is MetadataField => key !== "visible" && Object.hasOwn(fieldNames, key),
  );
}

export function overrideFields(target: ResetTarget) {
  return resetFields(target)
    .map((field) => fieldNames[field])
    .join("、");
}

export function hasOverrides(model: Model) {
  return hasMetadata(model.sources.manual) || hasMetadata(model.sources.static);
}
