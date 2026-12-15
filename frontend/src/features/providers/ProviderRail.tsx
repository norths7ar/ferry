import type { ReactNode } from "react";
import { DropdownMenu, Tooltip } from "@radix-ui/themes";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, ChevronDown, Plus } from "lucide-react";
import { modelsQuery } from "../../api/queries";
import { ProviderIcon } from "../../components/BrandIcons";
import { isKind, presetLabel } from "./provider-presets";
import { SelectionRail } from "./SelectionRail";
import type { ChatGPTStatus, Model, Preset, Provider } from "./types";

function countVisibleModels(models: Model[]) {
  const counts = new Map<string, number>();
  for (const model of models) {
    if (model.visible) counts.set(model.provider_id, (counts.get(model.provider_id) ?? 0) + 1);
  }
  return counts;
}

export function ProviderMenu({
  presets,
  onChoose,
}: {
  presets: Preset[];
  onChoose: (kind: Provider["kind"]) => void;
}) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger>
        <button type="button" className="btn-sec provider-add-button" disabled={!presets.length}>
          <Plus size={16} />
          添加提供商
          <ChevronDown size={14} />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Content align="start" sideOffset={6} className="provider-menu">
        {presets.map(
          ({ id, name }) =>
            isKind(id) && (
              <DropdownMenu.Item key={id} onSelect={() => onChoose(id)}>
                <ProviderIcon kind={id} size={19} />
                {presetLabel(id, name)}
              </DropdownMenu.Item>
            ),
        )}
      </DropdownMenu.Content>
    </DropdownMenu.Root>
  );
}

export function ProviderRail({
  providers,
  selectedId,
  chatgpt,
  addProvider,
  onSelect,
}: {
  providers: Provider[];
  selectedId: string;
  chatgpt?: ChatGPTStatus;
  addProvider: ReactNode;
  onSelect: (id: string) => void;
}) {
  const { data: counts } = useQuery({ ...modelsQuery, select: countVisibleModels });
  return (
    <aside className="provider-rail">
      <div className="provider-rail-title">提供商 · {providers.length}</div>
      <SelectionRail selectedKey={selectedId} label="提供商列表">
        {providers.map((provider) => {
          const selected = selectedId === provider.id;
          const chatgptProvider = provider.kind === "chatgpt";
          const ready = chatgptProvider
            ? Boolean(chatgpt?.logged_in && !chatgpt.needs_reauth)
            : provider.kind === "custom" || provider.has_api_key;
          return (
            <button
              key={provider.id}
              type="button"
              role="option"
              aria-selected={selected}
              tabIndex={selected ? 0 : -1}
              title={provider.name}
              className="provider-item"
              onClick={() => onSelect(provider.id)}
            >
              <ProviderIcon kind={provider.kind} size={21} />
              <span className="provider-item-name">{provider.name}</span>
              {!ready && (
                <Tooltip content={chatgptProvider ? "未登录" : "未配置 API Key"}>
                  <AlertCircle
                    size={14}
                    aria-label={chatgptProvider ? "未登录" : "未配置 API Key"}
                    color="var(--f-warn)"
                    className="provider-rail-warning"
                  />
                </Tooltip>
              )}
              {counts && <small title="可见模型">{counts.get(provider.id) ?? 0}</small>}
            </button>
          );
        })}
      </SelectionRail>

      {addProvider}
    </aside>
  );
}
