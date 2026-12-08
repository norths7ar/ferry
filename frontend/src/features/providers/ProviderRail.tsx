import { Flex, Tooltip } from "@radix-ui/themes";
import { AlertCircle, Plus } from "lucide-react";
import { ProviderIcon } from "../../components/BrandIcons";
import { SelectionRail } from "./SelectionRail";
import type { ChatGPTStatus, Provider } from "./types";

export function ProviderRail({
  providers,
  selectedId,
  chatgpt,
  canAdd,
  onSelect,
  onAdd,
}: {
  providers: Provider[];
  selectedId: string;
  chatgpt?: ChatGPTStatus;
  canAdd: boolean;
  onSelect: (id: string) => void;
  onAdd: () => void;
}) {
  return (
    <aside className="provider-rail">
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
              className={`provider-item${selected ? " active" : ""}`}
              onClick={() => onSelect(provider.id)}
            >
              <Flex align="center" gap="2" className="workspace-rail-label">
                <ProviderIcon kind={provider.kind} size={17} />
                <span className="provider-item-name">{provider.name}</span>
              </Flex>
              {ready ? (
                <span className="status-dot ok" />
              ) : (
                <Tooltip content={chatgptProvider ? "未登录" : "未配置 API Key"}>
                  <AlertCircle size={14} color="var(--f-warn)" className="provider-rail-warning" />
                </Tooltip>
              )}
            </button>
          );
        })}
      </SelectionRail>

      <button
        type="button"
        className="btn-primary provider-add-button"
        disabled={!canAdd}
        onClick={onAdd}
      >
        <Plus size={14} />
        添加提供商
      </button>
    </aside>
  );
}
