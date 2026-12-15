import { useState } from "react";
import type { Metadata, MetadataField } from "../../../lib/model-fields";
import type { Model, Provider } from "../types";

export const MODEL_LIMITS = ["context_length", "max_input_tokens", "max_output_tokens"] as const;
export const CODEX_LIMITS = ["codex_context_window", "codex_max_context_window"] as const;
const LIMITS = [...MODEL_LIMITS, ...CODEX_LIMITS] as const;
export type Limit = (typeof LIMITS)[number];

function initialDraft(model: Model | null) {
  const protocol: Provider["protocol"] | "" = model?.protocol ?? "";
  return {
    nativeId: model?.native_model_id ?? "",
    display_name: model?.display_name ?? "",
    priority: model?.priority.toString() ?? "0",
    visible: model?.visible ?? true,
    protocol,
    supports_reasoning: model?.supports_reasoning ?? null,
    input_modalities: model ? [...model.input_modalities] : ["text"],
    reasoning_levels: model ? [...model.reasoning_levels] : [],
    limits: Object.fromEntries(LIMITS.map((field) => [field, model?.[field]?.toString() ?? ""])),
  };
}

export function useModelDraft(model: Model | null, onDirty: () => void) {
  const [draft, setDraft] = useState(() => initialDraft(model));
  const [dirty, setDirty] = useState<Set<MetadataField>>(new Set());

  function change<K extends Exclude<keyof typeof draft, "limits">>(
    field: K,
    value: (typeof draft)[K],
  ) {
    setDraft((previous) => ({ ...previous, [field]: value }));
    if (field !== "nativeId" && field !== "visible") markDirty(field);
    else onDirty();
  }
  function markDirty(field: MetadataField) {
    onDirty();
    setDirty((previous) => new Set(previous).add(field));
  }
  function changeLimit(field: Limit, value: string) {
    setDraft((previous) => ({ ...previous, limits: { ...previous.limits, [field]: value } }));
    markDirty(field);
  }
  function toggle(field: "input_modalities" | "reasoning_levels", value: string) {
    const list = draft[field];
    change(field, list.includes(value) ? list.filter((item) => item !== value) : [...list, value]);
  }

  function buildMetadata(): Metadata {
    const { limits, visible, priority } = draft;
    const metadata: Metadata = {};
    if (!model || dirty.has("display_name"))
      metadata.display_name = draft.display_name.trim() || null;
    for (const field of LIMITS) {
      if (!model || dirty.has(field))
        metadata[field] = limits[field] ? Number(limits[field]) : null;
    }
    if (!model || dirty.has("supports_reasoning"))
      metadata.supports_reasoning = draft.supports_reasoning;
    if (!model || dirty.has("protocol")) metadata.protocol = draft.protocol || null;
    if (!model || dirty.has("input_modalities"))
      metadata.input_modalities = draft.input_modalities.length ? draft.input_modalities : ["text"];
    if (draft.supports_reasoning !== false && (!model || dirty.has("reasoning_levels")))
      metadata.reasoning_levels = draft.reasoning_levels;
    if (!model) metadata.visible = visible;
    if (!model || dirty.has("priority")) metadata.priority = Number(priority);

    return metadata;
  }
  return { draft, dirty, change, changeLimit, toggle, buildMetadata };
}
