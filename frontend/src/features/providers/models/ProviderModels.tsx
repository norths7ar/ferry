import { Fragment, type ReactNode } from "react";
import { Brain, ChevronRight, ScanEye } from "lucide-react";
import { protocols } from "../provider-protocols";
import type { Model, Provider } from "../types";

export function ProviderModels({
  models,
  provider,
  batch,
  all,
  editing,
  panel,
  visibilityPending,
  onVisibilityChange,
  onChoose,
  onEdit,
}: {
  models: Model[];
  provider: Provider;
  batch: string[] | null;
  all: boolean;
  editing: Model | null;
  panel: ReactNode;
  visibilityPending: boolean;
  onVisibilityChange: (model: Model, value: boolean) => void;
  onChoose: (id: string) => void;
  onEdit: (model: Model) => void;
}) {
  return (
    <>
      {models.map((m) => (
        <Fragment key={m.route_id}>
          <div
            className="modelRow"
            data-hidden={!all && !m.visible}
            data-current={editing?.route_id === m.route_id || batch?.includes(m.route_id)}
          >
            {batch ? (
              <input
                type="checkbox"
                aria-label={"勾选 " + m.display_name}
                checked={batch.includes(m.route_id)}
                onChange={() => onChoose(m.route_id)}
              />
            ) : (
              <button
                type="button"
                disabled={visibilityPending}
                className="visibilitySwitch"
                role="switch"
                aria-label={m.display_name + " 可见"}
                aria-checked={m.visible}
                onClick={() => onVisibilityChange(m, !m.visible)}
              />
            )}
            <button
              aria-expanded={batch ? undefined : editing?.route_id === m.route_id}
              className="rowLink"
              aria-label={(batch ? "选择 " : "编辑 ") + m.display_name}
              onClick={() => (batch ? onChoose(m.route_id) : onEdit(m))}
            >
              <strong>
                {m.display_name}
                {Object.keys(m.sources.manual).some((field) => field !== "visible") && (
                  <em title="手动覆盖" />
                )}
                {!all && !m.visible && <small>已隐藏</small>}
                {m.sources.listed === false && <small>上游未列出</small>}
              </strong>
              <code>{m.native_model_id}</code>
            </button>
            <span>{m.context_length ? m.context_length.toLocaleString("en-US") : "—"}</span>
            <span>
              {m.input_modalities.includes("image") && (
                <>
                  <ScanEye size={15} />
                  视觉
                </>
              )}
              {(m.supports_reasoning ?? m.reasoning_levels.length > 0) && (
                <>
                  <Brain size={15} />
                  <span title={m.reasoning_levels.join(" · ")}>推理</span>
                </>
              )}
              {m.protocol && m.protocol !== provider.protocol && (
                <small title="单模型出站协议覆盖">{protocols[m.protocol]}</small>
              )}
            </span>
            {!batch && <ChevronRight size={16} />}
          </div>
          {editing?.route_id === m.route_id && panel}
        </Fragment>
      ))}
    </>
  );
}
