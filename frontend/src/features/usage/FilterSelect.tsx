import { DropdownMenu } from "@radix-ui/themes";
import { ChevronDown } from "lucide-react";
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
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger>
        <button
          type="button"
          className={`filter-select ${className}`}
          aria-label={label}
          aria-description={selected?.label}
          title={selected?.label}
        >
          {selected?.kind && <ProviderIcon kind={selected.kind} size={17} />}
          <span>{selected?.label}</span>
          <ChevronDown size={14} aria-hidden="true" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Content align="start" className="filter-select-menu" collisionPadding={12}>
        <DropdownMenu.RadioGroup value={value} onValueChange={onValueChange} aria-label={label}>
          {options.map((option) => (
            <DropdownMenu.RadioItem key={option.value} value={option.value}>
              {option.kind && <ProviderIcon kind={option.kind} size={17} />}
              {option.label}
            </DropdownMenu.RadioItem>
          ))}
        </DropdownMenu.RadioGroup>
      </DropdownMenu.Content>
    </DropdownMenu.Root>
  );
}
