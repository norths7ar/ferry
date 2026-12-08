import { DropdownMenu, IconButton, Tooltip } from "@radix-ui/themes";
import { Monitor, Moon, Sun } from "lucide-react";
import { useThemeMode } from "./ThemeContext";
import type { AppearanceMode } from "./ThemeContext";
import "./theme.css";

const modes = [
  { value: "light", label: "浅色", icon: Sun },
  { value: "dark", label: "深色", icon: Moon },
  { value: "system", label: "跟随系统", icon: Monitor },
] satisfies { value: AppearanceMode; label: string; icon: typeof Sun }[];

export function ThemeToggle() {
  const { mode, setMode } = useThemeMode();
  const { label } = modes.find(({ value }) => value === mode) ?? modes[0];

  return (
    <DropdownMenu.Root modal={false}>
      <Tooltip content={`主题外观：${label}`}>
        <DropdownMenu.Trigger>
          <IconButton
            className="theme-toggle"
            size="2"
            variant="ghost"
            color="gray"
            aria-label={`切换主题外观，当前：${label}`}
          >
            <span className="theme-icon-stack" aria-hidden="true">
              {modes.map(({ value, icon: Icon }) => (
                <Icon
                  key={value}
                  size={22}
                  strokeWidth={1.65}
                  className="theme-mode-icon"
                  data-active={value === mode}
                />
              ))}
            </span>
          </IconButton>
        </DropdownMenu.Trigger>
      </Tooltip>
      <DropdownMenu.Content align="end">
        <DropdownMenu.RadioGroup
          aria-label="主题外观"
          value={mode}
          onValueChange={(value) => {
            const next = modes.find((option) => option.value === value);
            if (next) setMode(next.value);
          }}
        >
          {modes.map(({ value, label, icon: Icon }) => (
            <DropdownMenu.RadioItem key={value} value={value}>
              <Icon size={15} aria-hidden="true" />
              {label}
            </DropdownMenu.RadioItem>
          ))}
        </DropdownMenu.RadioGroup>
      </DropdownMenu.Content>
    </DropdownMenu.Root>
  );
}
