import { DropdownMenu } from "@radix-ui/themes";
import { ChevronDown } from "lucide-react";

import { ProviderIcon } from "../../components/BrandIcons";
import type { ModelChoice } from "./available-models";

export function CodexModelSelect({
  label,
  value,
  models,
  onChange,
  disabled,
  optional = false,
}: {
  label: string;
  value: string;
  models: ModelChoice[];
  onChange: (value: string) => void;
  disabled: boolean;
  optional?: boolean;
}) {
  const selected = models.find((model) => model.id === value);
  const duplicateName =
    selected && models.some((model) => model.id !== value && model.name === selected.name);
  const originalSetting = "使用客户端原设置";
  const caption = selected
    ? `${selected.name}${duplicateName ? ` · ${selected.providerName}` : ""}`
    : value
      ? `${value}（不在当前目录）`
      : optional
        ? originalSetting
        : "选择模型";

  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger>
        <button
          type="button"
          className="harness-choice"
          aria-label={label}
          title={selected ? `${selected.name} · ${selected.providerName}` : caption}
          disabled={disabled}
        >
          {selected && <ProviderIcon kind={selected.kind} size={17} />}
          <span>{caption}</span>
          <ChevronDown size={14} aria-hidden="true" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Content align="end" collisionPadding={12} className="harness-model-menu">
        <DropdownMenu.RadioGroup value={value} onValueChange={onChange} aria-label={label}>
          {optional && <DropdownMenu.RadioItem value="">{originalSetting}</DropdownMenu.RadioItem>}
          {models.map((model) => (
            <DropdownMenu.RadioItem key={model.id} value={model.id}>
              <span className="harness-model-option">
                <ProviderIcon kind={model.kind} size={17} />
                <span>{model.name}</span>
                <small>{model.providerName}</small>
              </span>
            </DropdownMenu.RadioItem>
          ))}
        </DropdownMenu.RadioGroup>
        {!models.length && <DropdownMenu.Item disabled>暂无可用文本模型</DropdownMenu.Item>}
      </DropdownMenu.Content>
    </DropdownMenu.Root>
  );
}
