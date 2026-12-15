import type { ReactElement, ReactNode } from "react";
import { DropdownMenu } from "@radix-ui/themes";

export function ChoiceMenu({
  value,
  onValueChange,
  label,
  trigger,
  content,
  children,
  footer,
}: {
  value: string;
  onValueChange: (value: string) => void;
  label: string;
  trigger: ReactElement;
  content: { className: string; align: "start" | "end" };
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger>{trigger}</DropdownMenu.Trigger>
      <DropdownMenu.Content {...content} collisionPadding={12}>
        <DropdownMenu.RadioGroup value={value} onValueChange={onValueChange} aria-label={label}>
          {children}
        </DropdownMenu.RadioGroup>
        {footer}
      </DropdownMenu.Content>
    </DropdownMenu.Root>
  );
}
