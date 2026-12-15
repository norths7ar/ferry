import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Select, TextField } from "@radix-ui/themes";
import { Check, RotateCcw, Trash2, X } from "lucide-react";
import { ErrorNotice } from "../../../components/ui";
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
  onDelete,
  onDirty,
  onSaving,
}: {
  model: Model | null;
  providerId: string;
  providerKind: Provider["kind"];
  providerProtocol: Protocol;
  onClose: () => void;
  onSaved: (visible: boolean) => Promise<void>;
  resetLabel?: string;
  onReset: (field?: MetadataField) => void;
  onDelete: () => void;
  onDirty: () => void;
  onSaving: (pending: boolean) => void;
}) {
  const [sources, showSources] = useState(false);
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

  const markDirty = (field: MetadataField) => {
    onDirty();
    setDirty((previous) => new Set(previous).add(field));
  };

  function label(field: MetadataField) {
    const changed = dirty.has(field);
    const manual = model && Object.hasOwn(model.sources.manual, field);
    const resettable = manual || (model && Object.hasOwn(model.sources.static, field));
    return (
      <div className="fi-caption">
        <span>{fieldNames[field]}</span>
        {model && (changed || manual || sources) && (
          <small className={changed ? "fi-pending" : ""}>
            {changed ? "待保存" : sourceLabels[model.field_sources[field]]}
          </small>
        )}
        {resettable && (
          <button
            type="button"
            aria-label={"恢复" + fieldNames[field]}
            title={"恢复" + fieldNames[field]}
            onClick={() => onReset(field)}
          >
            <RotateCcw size={12} />
          </button>
        )}
      </div>
    );
  }
  function limitField(field: Limit) {
    return (
      <div key={field}>
        {label(field)}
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
      </div>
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
      if (!model) metadata.visible = visible;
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
    onMutate: () => onSaving(true),
    onError: () => onSaving(false),
    onSuccess: () => onSaved(visible),
  });

  return (
    <form
      className="fi-editor"
      onSubmit={(e) => {
        e.preventDefault();
        if (!save.isPending && nativeId.trim() && (!model || dirty.size)) save.mutate();
      }}
    >
      {!model && (
        <div className="fi-head">
          <strong>添加静态模型</strong>
          <button type="button" className="btn-sec" onClick={onClose} aria-label="关闭模型编辑器">
            <X size={18} />
          </button>
        </div>
      )}
      <ErrorNotice error={save.error} />
      <fieldset disabled={save.isPending} className="fi-content">
        <div className="fi-section">
          {model && sources && label("visible")}
          {!model && (
            <label>
              {modelIdLabel}
              <TextField.Root
                required
                placeholder="例如 gemini-2.5-pro"
                value={nativeId}
                onChange={(e) => {
                  setNativeId(e.target.value);
                  onDirty();
                }}
              />
            </label>
          )}
          <div className="fi-pair fi-name">
            <div>
              {label("display_name")}
              <TextField.Root
                aria-label={fieldNames.display_name}
                value={displayName}
                placeholder={nativeId || "留空使用模型 ID"}
                onChange={(e) => {
                  setDisplayName(e.target.value);
                  markDirty("display_name");
                }}
              />
            </div>
            <div>
              {label("priority")}
              <TextField.Root
                type="number"
                aria-label={fieldNames.priority}
                step="1"
                required
                value={priority}
                onChange={(e) => {
                  setPriority(e.target.value);
                  markDirty("priority");
                }}
              />
            </div>
          </div>
          {!model && (
            <div className="fi-visibility">
              {label("visible")}
              <button
                type="button"
                role="switch"
                aria-label={fieldNames.visible}
                aria-checked={visible}
                onClick={() => {
                  setVisible(!visible);
                  onDirty();
                }}
              />
            </div>
          )}
          {providerKind !== "chatgpt" && (
            <div>
              {label("protocol")}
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
            </div>
          )}
        </div>
        <div className="fi-section">
          <div className="fi-trio">{MODEL_LIMITS.map(limitField)}</div>
          <div className="fi-pair">{CODEX_LIMITS.map(limitField)}</div>
        </div>
        <div className="fi-section">
          <div>
            {label("input_modalities")}
            <div className="fi-chips" role="group" aria-label={fieldNames.input_modalities}>
              {MODALITY_OPTIONS.map(({ id, label }) => (
                <button
                  type="button"
                  aria-pressed={modalities.includes(id)}
                  key={id}
                  onClick={() => toggleItem(modalities, id, setModalities, "input_modalities")}
                >
                  {modalities.includes(id) && <Check size={12} />}
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div>
            {label("supports_reasoning")}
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
          </div>
          {supportsReasoning !== false && (
            <div>
              {label("reasoning_levels")}
              <div className="fi-chips" role="group" aria-label={fieldNames.reasoning_levels}>
                {REASONING_OPTIONS.map((level) => (
                  <button
                    type="button"
                    aria-pressed={reasoning.includes(level)}
                    key={level}
                    onClick={() => toggleItem(reasoning, level, setReasoning, "reasoning_levels")}
                  >
                    {reasoning.includes(level) && <Check size={12} />}
                    {level}
                  </button>
                ))}
              </div>
              {additionalLevels.length > 0 && (
                <small>保留其他档位：{additionalLevels.join(" · ")}</small>
              )}
            </div>
          )}
        </div>
      </fieldset>
      <div className="fi-foot">
        {model && (
          <>
            <button
              className="btn-sec fi-delete"
              type="button"
              aria-label="删除模型"
              title="删除模型"
              disabled={save.isPending}
              onClick={onDelete}
            >
              <Trash2 size={16} />
            </button>
            <button
              className="btn-sec"
              type="button"
              aria-pressed={sources}
              onClick={() => showSources(!sources)}
            >
              {sources ? "收起来源" : "参数来源"}
            </button>
            {resetLabel && (
              <button
                className="btn-sec"
                type="button"
                disabled={save.isPending}
                onClick={() => onReset()}
              >
                <RotateCcw size={14} />
                {resetLabel}
              </button>
            )}
          </>
        )}
        <button
          className="btn-sec fi-cancel"
          type="button"
          disabled={save.isPending}
          onClick={onClose}
        >
          取消
        </button>
        <button
          type="submit"
          className="btn-primary"
          disabled={save.isPending || !nativeId.trim() || (!!model && !dirty.size)}
        >
          {model ? "保存" : "添加模型"}
        </button>
      </div>
    </form>
  );
}
