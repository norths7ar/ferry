import { useEffect, useId, useRef, useState } from "react";
import { Popover, TextField } from "@radix-ui/themes";
import { Check, ChevronDown, Search } from "lucide-react";
import "./combobox.css";

export function Combobox({
  value,
  onValueChange,
  options,
  label,
  placeholder,
}: {
  value: string;
  onValueChange: (value: string) => void;
  options: string[];
  label: string;
  placeholder?: string;
}) {
  const id = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const matches = options.filter((option) => option.toLowerCase().includes(value.toLowerCase()));
  const active = activeIndex >= 0 && activeIndex < matches.length ? activeIndex : -1;

  useEffect(() => {
    if (open && active >= 0) {
      listRef.current?.children[active]?.scrollIntoView({ block: "nearest" });
    }
  }, [open, active]);

  function choose(option: string) {
    onValueChange(option);
    setOpen(false);
    setActiveIndex(-1);
    inputRef.current?.focus();
  }

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Anchor virtualRef={rootRef} />
      <div ref={rootRef} className="combobox">
        <TextField.Root
          ref={inputRef}
          role="combobox"
          aria-label={label}
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={open ? id : undefined}
          aria-activedescendant={open && active >= 0 ? `${id}-${active}` : undefined}
          autoComplete="off"
          placeholder={placeholder}
          value={value}
          onFocus={() => setOpen(true)}
          onChange={(event) => {
            onValueChange(event.target.value);
            setActiveIndex(-1);
            setOpen(true);
          }}
          onKeyDown={(event) => {
            if (event.nativeEvent.isComposing) return;
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              setOpen(true);
              setActiveIndex(
                matches.length
                  ? event.key === "ArrowDown"
                    ? (active + 1) % matches.length
                    : active <= 0
                      ? matches.length - 1
                      : active - 1
                  : -1,
              );
            } else if (event.key === "Enter" && open && active >= 0) {
              event.preventDefault();
              choose(matches[active]);
            } else if (event.key === "Escape" || event.key === "Tab") {
              setOpen(false);
              setActiveIndex(-1);
            }
          }}
        >
          <TextField.Slot>
            <Search size={14} aria-hidden="true" />
          </TextField.Slot>
          <TextField.Slot side="right">
            <button
              type="button"
              className="combobox-toggle"
              tabIndex={-1}
              aria-label={`${open ? "收起" : "展开"}${label}候选`}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                inputRef.current?.focus();
                setOpen(!open);
              }}
            >
              <ChevronDown size={14} aria-hidden="true" />
            </button>
          </TextField.Slot>
        </TextField.Root>
      </div>
      <Popover.Content
        className="combobox-popup"
        align="start"
        sideOffset={5}
        collisionPadding={12}
        role="presentation"
        onOpenAutoFocus={(event) => event.preventDefault()}
        onCloseAutoFocus={(event) => event.preventDefault()}
        onInteractOutside={(event) => {
          if (event.target instanceof Node && rootRef.current?.contains(event.target))
            event.preventDefault();
        }}
      >
        <div ref={listRef} role="listbox" id={id} aria-label={label} className="combobox-list">
          {matches.map((option, index) => (
            <div
              key={option}
              id={`${id}-${index}`}
              role="option"
              aria-selected={value === option}
              className="combobox-option"
              data-highlighted={index === active || undefined}
              onMouseDown={(event) => event.preventDefault()}
              onMouseMove={() => setActiveIndex(index)}
              onClick={() => choose(option)}
            >
              <Check
                size={14}
                aria-hidden="true"
                className={value === option ? "" : "combobox-unchecked"}
              />
              <span>{option}</span>
            </div>
          ))}
        </div>
        {!matches.length && (
          <div className="combobox-empty" role="status">
            无匹配模型
          </div>
        )}
      </Popover.Content>
    </Popover.Root>
  );
}
