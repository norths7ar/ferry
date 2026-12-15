import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, Dialog, Flex, Select, Text, TextField } from "@radix-ui/themes";
import { LogIn, Trash2 } from "lucide-react";
import { ProviderIcon } from "../../components/BrandIcons";
import { ErrorNotice, Field } from "../../components/ui";
import { isProtocol, protocols } from "./provider-protocols";
import { MEANINGFUL_VARIANTS, presetLabel, visibleDestinations } from "./provider-presets";
import { keyPreviewQuery } from "./provider-queries";
import type { LoginMethod, Preset, Provider } from "./types";
import { useProviderEditorSave } from "./useProviderEditorSave";

type Protocol = Provider["protocol"];

export function ProviderEditor({
  providers,
  provider,
  kind,
  preset,
  onClose,
  onDelete,
  onStartChatGPT,
  onConnectionSaved,
  onSaved,
}: {
  providers: Provider[];
  provider: Provider | null;
  kind: Provider["kind"];
  preset?: Preset;
  onClose: () => void;
  onDelete: (provider: Provider) => void;
  onStartChatGPT: (method: LoginMethod, slug: string) => void;
  onConnectionSaved: (id: string) => void;
  onSaved: (message: string, id: string) => Promise<void>;
}) {
  const destChoices = preset ? visibleDestinations(preset) : [];
  const label = presetLabel(kind, preset?.name ?? kind);
  const [name, setName] = useState(provider?.name ?? label);
  const [slug, setSlug] = useState(provider?.slug ?? preset?.suggested_slug ?? "");
  const [destination, setDestination] = useState(
    provider
      ? (destChoices.find(
          (item) => item.base_url === provider.base_url && item.protocol === provider.protocol,
        )?.id ?? "")
      : (destChoices[0]?.id ?? ""),
  );
  const [customUrl, setCustomUrl] = useState(provider?.base_url ?? "");
  const [protocol, setProtocol] = useState<Protocol>(
    provider?.protocol ?? preset?.default_protocol ?? "openai-chat",
  );
  const [apiKey, setApiKey] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const isCustom = kind === "custom";
  const isChatGPT = kind === "chatgpt";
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
    slug,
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
  const creatingSubscription = isChatGPT && !provider;
  const slugError = !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)
    ? "请用小写字母或数字，可用短横线分隔。"
    : providers.some((item) => item.slug === slug && item.id !== existingConnection?.id)
      ? "此模型前缀已被其他提供商使用。"
      : "";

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
        if (!open && !save.isPending) onClose();
      }}
    >
      <Dialog.Content maxWidth="460px" aria-describedby={undefined}>
        <Dialog.Title className="provider-editor-title">
          <ProviderIcon kind={kind} size={22} />
          {existingConnection ? "编辑连接" : "添加提供商"} · {label}
        </Dialog.Title>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!creatingSubscription && !save.isPending && !slugError) save.mutate();
          }}
        >
          <Flex direction="column" gap="4" mt="3">
            <ErrorNotice error={save.error || keyPreview.error} />

            <Field
              label="模型 ID 前缀"
              hint={
                slugError ||
                (existingConnection && slug !== existingConnection.slug
                  ? "修改前缀后，客户端需要改用新的模型 ID。"
                  : `客户端模型 ID：${slug}/模型名`)
              }
            >
              <TextField.Root
                required
                aria-label="模型 ID 前缀"
                aria-invalid={!!slugError}
                value={slug}
                maxLength={64}
                autoCapitalize="none"
                spellCheck={false}
                disabled={save.isPending}
                onChange={(e) => setSlug(e.target.value)}
              />
            </Field>
            {creatingSubscription ? (
              <Flex direction="column" gap="3">
                <Text size="2" color="gray">
                  使用 Ferry 独立 OAuth 授权单账号，不影响 Codex 自身登录。
                </Text>
                <Flex justify="end" wrap="wrap" gap="2" mt="2">
                  <button type="button" className="btn-sec" onClick={onClose}>
                    取消
                  </button>
                  <button
                    type="button"
                    className="btn-sec"
                    disabled={!!slugError}
                    onClick={() => onStartChatGPT("device", slug)}
                  >
                    设备码登录
                  </button>
                  <button
                    type="button"
                    className="btn-primary"
                    disabled={!!slugError}
                    onClick={() => onStartChatGPT("browser", slug)}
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

                {!isChatGPT && (
                  <>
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
                  </>
                )}
                <Flex justify="end" wrap="wrap" gap="2" mt="2" className="provider-editor-actions">
                  {existingConnection && (
                    <button
                      type="button"
                      className="btn-sec danger"
                      onClick={() => onDelete(existingConnection)}
                    >
                      <Trash2 size={15} />
                      删除
                    </button>
                  )}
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
                    disabled={save.isPending || !name.trim() || !effectiveUrl || !!slugError}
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
