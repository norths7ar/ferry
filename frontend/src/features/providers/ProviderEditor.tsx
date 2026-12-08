import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Dialog, Flex, Select, Text, TextField } from "@radix-ui/themes";
import { LogIn } from "lucide-react";
import { ProviderIcon } from "../../components/BrandIcons";
import { ErrorNotice, Field } from "../../components/ui";
import { isProtocol, protocols } from "./provider-protocols";
import { isKind, MEANINGFUL_VARIANTS, presetLabel, visibleDestinations } from "./provider-presets";
import { keyPreviewQuery } from "./provider-queries";
import type { LoginMethod, Preset, Provider } from "./types";
import { useProviderEditorSave } from "./useProviderEditorSave";

type Protocol = Provider["protocol"];

export function ProviderEditor({
  provider,
  presets,
  hasChatGPT,
  onClose,
  onStartChatGPT,
  onConnectionSaved,
  onSaved,
}: {
  provider: Provider | null;
  presets: Preset[];
  hasChatGPT: boolean;
  onClose: () => void;
  onStartChatGPT: (method: LoginMethod) => Promise<void>;
  onConnectionSaved: (id: string) => void;
  onSaved: (message: string, id: string) => Promise<void>;
}) {
  const selectablePresets = presets.filter((item) => !(item.id === "chatgpt" && hasChatGPT));
  const initial =
    selectablePresets.find((item) => item.id === (provider?.kind ?? "openai")) ??
    selectablePresets[0];
  const initialKind: Provider["kind"] =
    provider?.kind ?? (initial && isKind(initial.id) ? initial.id : "openai");
  const [kind, setKind] = useState<Provider["kind"]>(initialKind);
  const [name, setName] = useState(
    provider?.name ?? (initial ? presetLabel(initial.id, initial.name) : ""),
  );
  const [destination, setDestination] = useState(
    !initial
      ? ""
      : provider
        ? (visibleDestinations(initial).find(
            (item) => item.base_url === provider.base_url && item.protocol === provider.protocol,
          )?.id ?? "")
        : (visibleDestinations(initial)[0]?.id ?? ""),
  );
  const [customUrl, setCustomUrl] = useState(provider?.base_url ?? "");
  const [protocol, setProtocol] = useState<Protocol>(
    provider?.protocol ?? initial?.default_protocol ?? "openai-chat",
  );
  const [apiKey, setApiKey] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const [startingOAuth, setStartingOAuth] = useState(false);

  const preset = presets.find((item) => item.id === kind);
  const isCustom = kind === "custom";
  const isChatGPT = kind === "chatgpt";
  const destChoices = preset ? visibleDestinations(preset) : [];
  const selectedDest = destChoices.find((item) => item.id === destination);
  const defaultUrl = selectedDest?.base_url || preset?.default_base_url || "";
  const effectiveUrl = customUrl.trim() || (isCustom ? "" : defaultUrl);
  const showVariants = MEANINGFUL_VARIANTS.has(kind) && destChoices.length > 1;
  const matchedVariant = destChoices.find(
    (item) => item.base_url === effectiveUrl && item.protocol === protocol,
  );
  const keyPreview = useQuery(keyPreviewQuery(provider?.id, isChatGPT));
  const hasKey = keyPreview.data?.configured ?? provider?.has_api_key ?? false;
  const { save, savedConnection } = useProviderEditorSave({
    provider,
    kind,
    name,
    destination,
    customUrl,
    effectiveUrl,
    protocol,
    apiKey,
    clearKey,
    onKeyCommitted: () => setApiKey(""),
    onConnectionSaved,
    onSaved,
  });
  const existingConnection = savedConnection ?? provider;

  const selectKind = (value: string) => {
    if (!isKind(value)) return;
    const next = presets.find((item) => item.id === value);
    const nextChoices = next ? visibleDestinations(next) : [];
    setKind(value);
    setName(next ? presetLabel(next.id, next.name) : "");
    setDestination(nextChoices[0]?.id ?? "");
    setCustomUrl("");
    setProtocol(nextChoices[0]?.protocol ?? next?.default_protocol ?? "openai-chat");
  };

  const selectDestination = (value: string) => {
    const next = destChoices.find((item) => item.id === value);
    if (next) {
      setDestination(value);
      setCustomUrl("");
      setProtocol(next.protocol);
    }
  };

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !save.isPending && !startingOAuth) onClose();
      }}
    >
      <Dialog.Content maxWidth="640px" aria-describedby={undefined}>
        <Dialog.Title>{existingConnection ? "编辑提供商" : "添加提供商"}</Dialog.Title>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!isChatGPT && !save.isPending) save.mutate();
          }}
        >
          <Flex direction="column" gap="4" mt="3">
            <ErrorNotice error={save.error || keyPreview.error} />

            {existingConnection ? (
              <div className="field">
                <Text size="2" weight="medium">
                  提供商类型
                </Text>
                <Flex align="center" gap="2">
                  <ProviderIcon kind={kind} size={15} />
                  <Text size="2">{presetLabel(kind, preset?.name ?? kind)}</Text>
                </Flex>
              </div>
            ) : (
              <Field label="提供商类型">
                <Select.Root
                  value={kind}
                  onValueChange={selectKind}
                  disabled={save.isPending || startingOAuth}
                >
                  <Select.Trigger aria-label="提供商类型" />
                  <Select.Content position="popper">
                    {selectablePresets.map((item) => (
                      <Select.Item key={item.id} value={item.id}>
                        <Flex align="center" gap="2">
                          <ProviderIcon kind={item.id} size={15} />
                          <span>{presetLabel(item.id, item.name)}</span>
                        </Flex>
                      </Select.Item>
                    ))}
                  </Select.Content>
                </Select.Root>
              </Field>
            )}

            {isChatGPT ? (
              <Flex direction="column" gap="3">
                <Text size="2" color="gray">
                  使用 Ferry 独立 OAuth 授权单账号，不影响 Codex 自身登录。
                </Text>
                <Flex justify="end" gap="2" mt="2">
                  <button
                    type="button"
                    className="btn-sec"
                    disabled={startingOAuth}
                    onClick={onClose}
                  >
                    取消
                  </button>
                  <button
                    type="button"
                    className="btn-sec"
                    disabled={startingOAuth}
                    onClick={async () => {
                      setStartingOAuth(true);
                      try {
                        await onStartChatGPT("device");
                      } finally {
                        setStartingOAuth(false);
                      }
                    }}
                  >
                    设备码登录
                  </button>
                  <button
                    type="button"
                    className="btn-primary"
                    disabled={startingOAuth}
                    onClick={async () => {
                      setStartingOAuth(true);
                      try {
                        await onStartChatGPT("browser");
                      } finally {
                        setStartingOAuth(false);
                      }
                    }}
                  >
                    <LogIn size={14} />
                    浏览器登录
                  </button>
                </Flex>
              </Flex>
            ) : (
              <fieldset className="provider-editor-fields" disabled={save.isPending}>
                <Field label="显示名称">
                  <TextField.Root
                    required
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    aria-label="显示名称"
                  />
                </Field>

                {showVariants && (
                  <Field label="接入入口">
                    <Select.Root
                      value={matchedVariant?.id ?? "custom-connection"}
                      onValueChange={selectDestination}
                      disabled={save.isPending}
                    >
                      <Select.Trigger aria-label="接入入口" />
                      <Select.Content position="popper">
                        {!matchedVariant && (
                          <Select.Item value="custom-connection">自定义连接</Select.Item>
                        )}
                        {destChoices.map((item) => (
                          <Select.Item key={item.id} value={item.id}>
                            {item.name}
                          </Select.Item>
                        ))}
                      </Select.Content>
                    </Select.Root>
                  </Field>
                )}

                <div className="provider-editor-connection">
                  <Field label="服务地址" hint={isCustom ? undefined : "留空使用默认地址"}>
                    <TextField.Root
                      required={isCustom}
                      type="url"
                      placeholder={
                        isCustom
                          ? "https://example.com/v1"
                          : selectedDest?.base_url || preset?.default_base_url || ""
                      }
                      value={customUrl}
                      onChange={(event) => setCustomUrl(event.target.value)}
                    />
                  </Field>
                  <Field label="出站协议">
                    <Select.Root
                      value={protocol}
                      disabled={kind === "google-ai-studio" || save.isPending}
                      onValueChange={(value) => {
                        if (isProtocol(value)) setProtocol(value);
                      }}
                    >
                      <Select.Trigger aria-label="出站协议" />
                      <Select.Content position="popper">
                        {(preset?.protocols ?? Object.keys(protocols).filter(isProtocol)).map(
                          (value) => (
                            <Select.Item value={value} key={value}>
                              {protocols[value]}
                            </Select.Item>
                          ),
                        )}
                      </Select.Content>
                    </Select.Root>
                  </Field>
                </div>

                <Flex direction="column" gap="2">
                  <Field label={hasKey ? "新 API Key" : "API Key（可选）"}>
                    <TextField.Root
                      type="password"
                      autoComplete="new-password"
                      disabled={clearKey}
                      placeholder={
                        hasKey
                          ? "留空保留当前 API Key"
                          : isCustom
                            ? "本地免鉴权服务可留空"
                            : "可稍后配置"
                      }
                      value={apiKey}
                      onChange={(event) => setApiKey(event.target.value)}
                    />
                  </Field>
                  {hasKey && (
                    <Flex align="center" justify="between" gap="2" wrap="wrap">
                      <Text size="2" color="gray" aria-live="polite">
                        {clearKey ? (
                          "保存后清除当前 API Key"
                        ) : keyPreview.data?.preview ? (
                          <>
                            当前 API Key：<code>{keyPreview.data.preview}</code>
                          </>
                        ) : (
                          "已配置 API Key"
                        )}
                      </Text>
                      {(clearKey || !apiKey.trim()) && (
                        <Button
                          type="button"
                          variant="ghost"
                          color={clearKey ? "gray" : "red"}
                          size="1"
                          onClick={() => setClearKey(!clearKey)}
                        >
                          {clearKey ? "撤销清除" : "清除 API Key"}
                        </Button>
                      )}
                    </Flex>
                  )}
                </Flex>

                <Flex justify="end" gap="2" mt="2">
                  <button
                    type="button"
                    className="btn-sec"
                    disabled={save.isPending}
                    onClick={onClose}
                  >
                    {savedConnection ? "关闭" : "取消"}
                  </button>
                  <button
                    type="submit"
                    className="btn-primary"
                    disabled={save.isPending || !name.trim() || !effectiveUrl}
                  >
                    {save.isPending ? "保存中…" : existingConnection ? "保存" : "添加"}
                  </button>
                </Flex>
              </fieldset>
            )}
          </Flex>
        </form>
      </Dialog.Content>
    </Dialog.Root>
  );
}
