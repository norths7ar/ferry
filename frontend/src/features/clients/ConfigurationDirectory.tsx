import { useRef, useState } from "react";
import { Dialog, Flex, TextField } from "@radix-ui/themes";
import { Folder, Pencil } from "lucide-react";

import { Field } from "../../components/ui";
import { clientNames, type Client } from "./client-config";

export function ConfigurationDirectory({
  client,
  configPath,
  target,
  placeholder,
  disabled,
  onSelect,
}: {
  client: Client;
  configPath: string;
  target: string;
  placeholder: string | undefined;
  disabled: boolean;
  onSelect: (target: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const setting = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const name = clientNames[client];

  return (
    <div className="harness-setting" ref={setting} tabIndex={-1}>
      <span className="harness-setting-label">
        <Folder size={15} />
        配置路径
      </span>
      <button
        type="button"
        className="harness-choice harness-path"
        ref={trigger}
        title={configPath}
        aria-label={`修改 ${name} 配置目录`}
        disabled={disabled}
        onClick={() => {
          setInput(target);
          setOpen(true);
        }}
      >
        <span dir="auto">{configPath}</span>
        <Pencil size={13} aria-hidden="true" />
      </button>
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Content
          maxWidth="600px"
          aria-describedby={undefined}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            // A different directory can temporarily disable its button while status is checked.
            if (trigger.current?.disabled) setting.current?.focus();
            else trigger.current?.focus();
          }}
        >
          <Dialog.Title>{name} 配置目录</Dialog.Title>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              onSelect(input.trim());
              setOpen(false);
            }}
          >
            <Field label="客户端根目录" hint="留空使用客户端默认目录">
              <TextField.Root
                value={input}
                onChange={(event) => setInput(event.target.value)}
                placeholder={placeholder}
              />
            </Field>
            <Flex justify="end" gap="2" mt="5">
              <button type="button" className="btn-sec" onClick={() => setOpen(false)}>
                取消
              </button>
              <button type="submit" className="btn-primary">
                使用此目录
              </button>
            </Flex>
          </form>
        </Dialog.Content>
      </Dialog.Root>
    </div>
  );
}
