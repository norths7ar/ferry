import { DropdownMenu } from "@radix-ui/themes";
import { ChevronDown } from "lucide-react";
import { ChoiceMenu } from "../../components/ChoiceMenu";
import { ProviderIcon } from "../../components/BrandIcons";

export function FilterSelect({
  value,
  onValueChange,
  label,
  options,
  className = "",
}: {
  value: string;
  onValueChange: (value: string) => void;
  label: string;
  options: { value: string; label: string; kind?: string }[];
  className?: string;
}) {
  const selected = options.find((option) => option.value === value);
  return (
    <ChoiceMenu
      value={value}
      onValueChange={onValueChange}
      label={label}
      trigger={
        <button
          type="button"
          aria-label={label}
          className={`filter-select ${className}`}
          aria-description={selected?.label}
          title={selected?.label}
        >
          {selected?.kind && <ProviderIcon kind={selected.kind} size={17} />}
          <span>{selected?.label}</span>
          <ChevronDown size={14} aria-hidden="true" />
        </button>
      }
      content={{ align: "start", className: "filter-select-menu" }}
    >
      {options.map((option) => (
        <DropdownMenu.RadioItem key={option.value} value={option.value}>
          {option.kind && <ProviderIcon kind={option.kind} size={17} />}
          {option.label}
        </DropdownMenu.RadioItem>
      ))}
    </ChoiceMenu>
  );
}
