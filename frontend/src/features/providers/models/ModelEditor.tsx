import { useId, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Dialog, Flex, Grid, Select, Switch, Text, TextField } from "@radix-ui/themes";
import { Check, RotateCcw } from "lucide-react";
import { ErrorNotice, Field } from "../../../components/ui";
import {
  fieldNames,
  modelIdLabel,
  sourceLabels,
  type Metadata,
  type MetadataField,
} from "../../../lib/model-fields";
import { isProtocol, protocols } from "../provider-protocols";
import type { Model, Provider } from "../types";
import { createStaticModel, updateModelMetadata } from "./model-requests";

type Protocol = Provider["protocol"];
const MODEL_LIMITS = ["context_length", "max_input_tokens", "max_output_tokens"] as const;
const CODEX_LIMITS = ["codex_context_window", "codex_max_context_window"] as const;
const LIMITS = [...MODEL_LIMITS, ...CODEX_LIMITS] as const;
type Limit = (typeof LIMITS)[number];

const MODALITY_OPTIONS = [
  { id: "text", label: "文本" },
  { id: "image", label: "图片" },
  { id: "pdf", label: "PDF" },
  { id: "audio", label: "音频" },
  { id: "video", label: "视频" },
] as const;

const REASONING_OPTIONS = ["none", "minimal", "low", "medium", "high", "xhigh", "max"];

export function ModelEditor({
  model,
  providerId,
  providerKind,
  providerProtocol,
  onClose,
  onSaved,
  resetLabel,
  onReset,
}: {
  model: Model | null;
  providerId: string;
  providerKind: Provider["kind"];
  providerProtocol: Protocol;
  onClose: () => void;
  onSaved: () => Promise<void>;
  resetLabel?: string;
  onReset: () => void;
}) {
  const modalitiesLabel = useId();
  const reasoningLabel = useId();
  const [nativeId, setNativeId] = useState(model?.native_model_id ?? "");
  const [displayName, setDisplayName] = useState(model?.display_name ?? "");
  const [limits, setLimits] = useState(() =>
    Object.fromEntries(LIMITS.map((field) => [field, model?.[field]?.toString() ?? ""])),
  );
  const [supportsReasoning, setSupportsReasoning] = useState(model?.supports_reasoning ?? null);
  const [protocolOverride, setProtocolOverride] = useState<Protocol | "">(model?.protocol ?? "");
  const [modalities, setModalities] = useState<string[]>(
    model ? [...model.input_modalities] : ["text"],
  );
  const [reasoning, setReasoning] = useState<string[]>(model ? [...model.reasoning_levels] : []);
  const [visible, setVisible] = useState(model?.visible ?? true);
  const [priority, setPriority] = useState(model?.priority.toString() ?? "0");
  const [dirty, setDirty] = useState<Set<MetadataField>>(new Set());
  const additionalLevels = reasoning.filter((level) => !REASONING_OPTIONS.includes(level));

  const markDirty = (field: MetadataField) => setDirty((previous) => new Set(previous).add(field));

  function label(field: MetadataField) {
    if (!model) return fieldNames[field];
    return (
      <>
        {fieldNames[field]}
        <Text ml="2" size="1" color="gray" weight="regular">
          {dirty.has(field) ? "待保存" : sourceLabels[model.field_sources[field]]}
        </Text>
      </>
    );
  }

  function limitField(field: Limit) {
    return (
      <Field key={field} label={label(field)}>
        <TextField.Root
          type="number"
          min="1"
          step="1"
          placeholder="未知"
          value={limits[field]}
          onChange={(event) => {
            setLimits({ ...limits, [field]: event.target.value });
            markDirty(field);
          }}
          aria-label={fieldNames[field]}
        />
      </Field>
    );
  }

  const toggleItem = (
    list: string[],
    value: string,
    setter: (next: string[]) => void,
    field: MetadataField,
  ) => {
    const next = list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
    setter(next);
    markDirty(field);
  };

  const save = useMutation({
    mutationFn: async () => {
      const metadata: Metadata = {};
      if (!model || dirty.has("display_name")) metadata.display_name = displayName.trim() || null;
      for (const field of LIMITS) {
        if (!model || dirty.has(field))
          metadata[field] = limits[field] ? Number(limits[field]) : null;
      }
      if (!model || dirty.has("supports_reasoning"))
        metadata.supports_reasoning = supportsReasoning;
      if (!model || dirty.has("protocol")) metadata.protocol = protocolOverride || null;
      if (!model || dirty.has("input_modalities"))
        metadata.input_modalities = modalities.length ? modalities : ["text"];
      if (supportsReasoning !== false && (!model || dirty.has("reasoning_levels")))
        metadata.reasoning_levels = reasoning;
      if (!model || dirty.has("visible")) metadata.visible = visible;
      if (!model || dirty.has("priority")) metadata.priority = Number(priority);

      if (model) {
        await updateModelMetadata({ route_id: model.route_id, metadata });
      } else {
        await createStaticModel({
          provider_id: providerId,
          native_model_id: nativeId.trim(),
          metadata,
        });
      }
    },
    onSuccess: onSaved,
  });

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !save.isPending) onClose();
      }}
    >
      <Dialog.Content maxWidth="640px" aria-describedby={undefined}>
        <Dialog.Title>{model ? "编辑模型" : "添加静态模型"}</Dialog.Title>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <Flex direction="column" gap="4" mt="3">
            <ErrorNotice error={save.error} />

            {!model && (
              <Field label={modelIdLabel}>
                <TextField.Root
                  required
                  placeholder="例如 gemini-2.5-pro"
                  value={nativeId}
                  onChange={(event) => setNativeId(event.target.value)}
                  aria-label={modelIdLabel}
                />
              </Field>
            )}

            <Grid columns={{ initial: "1", xs: "2fr 1fr" }} gap="3">
              <Field label={label("display_name")}>
                <TextField.Root
                  value={displayName}
                  placeholder={nativeId || "留空使用模型 ID"}
                  onChange={(event) => {
                    setDisplayName(event.target.value);
                    markDirty("display_name");
                  }}
                  aria-label={fieldNames.display_name}
                />
              </Field>

              <Field label={label("priority")}>
                <TextField.Root
                  type="number"
                  step="1"
                  required
                  value={priority}
                  onChange={(event) => {
                    setPriority(event.target.value);
                    markDirty("priority");
                  }}
                  aria-label={fieldNames.priority}
                />
              </Field>
            </Grid>

            <Grid columns={{ initial: "1", xs: "3" }} gap="3">
              {MODEL_LIMITS.map(limitField)}
            </Grid>
            <Grid columns={{ initial: "1", xs: "2" }} gap="3">
              {CODEX_LIMITS.map(limitField)}
            </Grid>

            <Grid columns={{ initial: "1", xs: "2" }} gap="3">
              {providerKind !== "chatgpt" && (
                <Field label={label("protocol")}>
                  <Select.Root
                    value={protocolOverride || "__inherit__"}
                    onValueChange={(value) => {
                      if (value === "__inherit__") {
                        setProtocolOverride("");
                        markDirty("protocol");
                      } else if (isProtocol(value)) {
                        setProtocolOverride(value);
                        markDirty("protocol");
                      }
                    }}
                  >
                    <Select.Trigger aria-label={fieldNames.protocol} />
                    <Select.Content position="popper">
                      <Select.Item value="__inherit__">
                        继承提供商（{protocols[providerProtocol]}）
                      </Select.Item>
                      {Object.keys(protocols)
                        .filter(isProtocol)
                        .map((value) => (
                          <Select.Item key={value} value={value}>
                            {protocols[value]}
                          </Select.Item>
                        ))}
                    </Select.Content>
                  </Select.Root>
                </Field>
              )}
              <Field label={label("supports_reasoning")}>
                <Select.Root
                  value={supportsReasoning === null ? "unknown" : String(supportsReasoning)}
                  onValueChange={(value) => {
                    setSupportsReasoning(value === "unknown" ? null : value === "true");
                    markDirty("supports_reasoning");
                  }}
                >
                  <Select.Trigger aria-label={fieldNames.supports_reasoning} />
                  <Select.Content position="popper">
                    <Select.Item value="unknown">未知</Select.Item>
                    <Select.Item value="true">支持</Select.Item>
                    <Select.Item value="false">不支持</Select.Item>
                  </Select.Content>
                </Select.Root>
              </Field>
            </Grid>

            <div className="field">
              <Text id={modalitiesLabel} size="2" weight="medium">
                {label("input_modalities")}
              </Text>
              <div className="chip-group" role="group" aria-labelledby={modalitiesLabel}>
                {MODALITY_OPTIONS.map((item) => {
                  const active = modalities.includes(item.id);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      aria-pressed={active}
                      className={`chip-toggle${active ? " active" : ""}`}
                      onClick={() =>
                        toggleItem(modalities, item.id, setModalities, "input_modalities")
                      }
                    >
                      {active && <Check size={12} />}
                      {item.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {supportsReasoning !== false && (
              <div className="field">
                <Text id={reasoningLabel} size="2" weight="medium">
                  {label("reasoning_levels")}
                </Text>
                <div className="chip-group" role="group" aria-labelledby={reasoningLabel}>
                  {REASONING_OPTIONS.map((level) => {
                    const active = reasoning.includes(level);
                    return (
                      <button
                        key={level}
                        type="button"
                        aria-pressed={active}
                        className={`chip-toggle${active ? " active" : ""}`}
                        onClick={() =>
                          toggleItem(reasoning, level, setReasoning, "reasoning_levels")
                        }
                      >
                        {active && <Check size={12} />}
                        {level}
                      </button>
                    );
                  })}
                </div>
                {additionalLevels.length > 0 && (
                  <Text size="1" color="gray">
                    保留其他档位：{additionalLevels.join(" · ")}
                  </Text>
                )}
              </div>
            )}

            <Flex justify="between" align="center">
              <Text size="2" weight="medium">
                {label("visible")}
              </Text>
              <Switch
                aria-label={fieldNames.visible}
                checked={visible}
                onCheckedChange={(checked) => {
                  setVisible(checked);
                  markDirty("visible");
                }}
              />
            </Flex>

            <Flex justify="end" gap="2" mt="2" wrap="wrap">
              {resetLabel && (
                <button
                  type="button"
                  className="btn-sec model-reset-action"
                  disabled={save.isPending}
                  onClick={onReset}
                >
                  <RotateCcw size={14} />
                  {resetLabel}
                </button>
              )}
              <button type="button" className="btn-sec" disabled={save.isPending} onClick={onClose}>
                取消
              </button>
              <button
                type="submit"
                className="btn-primary"
                disabled={
                  save.isPending || !nativeId.trim() || (model !== null && dirty.size === 0)
                }
              >
                {save.isPending ? "保存中…" : "保存"}
              </button>
            </Flex>
          </Flex>
        </form>
      </Dialog.Content>
    </Dialog.Root>
  );
}
