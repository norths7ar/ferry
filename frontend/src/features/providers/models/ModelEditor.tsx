import { useId, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Dialog, Flex, Grid, Select, Switch, Text, TextField } from "@radix-ui/themes";
import { Check, RotateCcw } from "lucide-react";
import type { components } from "../../../api/schema";
import { ErrorNotice, Field } from "../../../components/ui";
import { isProtocol, protocols } from "../provider-protocols";
import type { Model, Provider } from "../types";
import { createStaticModel, updateModelMetadata } from "./model-requests";

type Protocol = Provider["protocol"];
type Metadata = components["schemas"]["MetadataInput"];
type MetadataField =
  | "display_name"
  | "context_length"
  | "input_modalities"
  | "reasoning_levels"
  | "visible"
  | "priority"
  | "protocol";

const MODALITY_OPTIONS = [
  { id: "text", label: "文本" },
  { id: "image", label: "图片" },
] as const;

const REASONING_OPTIONS = ["none", "minimal", "low", "medium", "high", "xhigh"] as const;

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
  const [context, setContext] = useState(model?.context_length?.toString() ?? "");
  const [protocolOverride, setProtocolOverride] = useState<Protocol | "">(model?.protocol ?? "");
  const [modalities, setModalities] = useState<string[]>(
    model ? [...model.input_modalities] : ["text"],
  );
  const [reasoning, setReasoning] = useState<string[]>(model ? [...model.reasoning_levels] : []);
  const [visible, setVisible] = useState(model?.visible ?? true);
  const [priority, setPriority] = useState(model?.priority.toString() ?? "0");
  const [dirty, setDirty] = useState<Set<MetadataField>>(new Set());

  const markDirty = (field: MetadataField) => setDirty((previous) => new Set(previous).add(field));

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
      if (!model || dirty.has("context_length"))
        metadata.context_length = context.trim() ? Number(context) : null;
      if (!model || dirty.has("protocol")) metadata.protocol = protocolOverride || null;
      if (!model || dirty.has("input_modalities"))
        metadata.input_modalities = modalities.length ? modalities : ["text"];
      if (!model || dirty.has("reasoning_levels")) metadata.reasoning_levels = reasoning;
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
      <Dialog.Content maxWidth="480px" aria-describedby={undefined}>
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
              <Field label="模型 ID">
                <TextField.Root
                  required
                  placeholder="例如 gemini-2.5-pro"
                  value={nativeId}
                  onChange={(event) => setNativeId(event.target.value)}
                  aria-label="模型 ID"
                />
              </Field>
            )}

            <Field label="显示名称">
              <TextField.Root
                value={displayName}
                placeholder={nativeId || "留空使用模型 ID"}
                onChange={(event) => {
                  setDisplayName(event.target.value);
                  markDirty("display_name");
                }}
                aria-label="显示名称"
              />
            </Field>

            <Grid columns="2" gap="3">
              <Field label="上下文长度">
                <TextField.Root
                  type="number"
                  min="1"
                  step="1"
                  placeholder="留空为未知"
                  value={context}
                  onChange={(event) => {
                    setContext(event.target.value);
                    markDirty("context_length");
                  }}
                  aria-label="上下文长度"
                />
              </Field>
              <Field label="排序优先级">
                <TextField.Root
                  type="number"
                  step="1"
                  required
                  value={priority}
                  onChange={(event) => {
                    setPriority(event.target.value);
                    markDirty("priority");
                  }}
                  aria-label="排序优先级"
                />
              </Field>
            </Grid>

            {providerKind !== "chatgpt" && (
              <Field label="出站协议覆盖" hint="默认继承提供商协议，多协议聚合接口可按模型指定">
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
                  <Select.Trigger aria-label="出站协议覆盖" />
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

            <div className="field">
              <Text id={modalitiesLabel} size="2" weight="medium">
                输入模态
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

            <div className="field">
              <Text id={reasoningLabel} size="2" weight="medium">
                推理档位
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
                      onClick={() => toggleItem(reasoning, level, setReasoning, "reasoning_levels")}
                    >
                      {active && <Check size={12} />}
                      {level}
                    </button>
                  );
                })}
              </div>
            </div>

            <Flex justify="between" align="center">
              <Text size="2" weight="medium">
                向客户端展示
              </Text>
              <Switch
                aria-label="向客户端展示"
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
