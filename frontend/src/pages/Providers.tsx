import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Badge,
  Box,
  Callout,
  Code,
  Dialog,
  DropdownMenu,
  Flex,
  Grid,
  Heading,
  IconButton,
  Link,
  SegmentedControl,
  Select,
  Switch,
  Table,
  Text,
  TextField,
  Tooltip,
} from "@radix-ui/themes";
import {
  AlertCircle,
  Brain,
  Check,
  ExternalLink,
  Image as ImageIcon,
  KeyRound,
  LogIn,
  LogOut,
  MoreHorizontal,
  Pencil,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Square,
  Trash2,
} from "lucide-react";
import { api, queryString } from "../api/client";
import type { components } from "../api/schema";
import { useAuthSession } from "../components/AuthSession";
import { ProviderIcon } from "../components/BrandIcons";
import {
  ConfirmDialog,
  CopyablePill,
  DataTable,
  Disclosure,
  EmptyState,
  ErrorNotice,
  Field,
  Loading,
  StatusBadge,
  formatContext,
  formatNumber,
} from "../components/ui";

type Provider = components["schemas"]["ProviderView"];
type Preset = components["schemas"]["PresetView"];
type Create = components["schemas"]["ProviderCreate"];
type Protocol = Provider["protocol"];
type Model = components["schemas"]["ModelView"];
type Metadata = components["schemas"]["MetadataInput"];
type ChatGPTStatus = components["schemas"]["ChatGPTStatus"];
type LoginStarted = components["schemas"]["LoginStarted"];
type LoginRequest = components["schemas"]["LoginRequest"];
type MetadataField =
  | "display_name"
  | "context_length"
  | "input_modalities"
  | "reasoning_levels"
  | "visible"
  | "priority"
  | "protocol";

const protocols: Record<Protocol, string> = {
  "openai-chat": "OpenAI Chat Completions",
  "openai-responses": "OpenAI Responses",
  anthropic: "Anthropic Messages",
  "google-genai": "Google GenAI",
};

const kinds: Create["kind"][] = [
  "openai",
  "chatgpt",
  "deepseek",
  "mimo",
  "opencode-zen",
  "opencode-go",
  "google-ai-studio",
  "custom",
];

const MEANINGFUL_VARIANTS = new Set<string>(["deepseek", "mimo", "opencode-go"]);

const PRESET_DISPLAY_NAMES: Record<string, string> = {
  openai: "OpenAI",
  chatgpt: "ChatGPT 订阅",
  deepseek: "DeepSeek",
  mimo: "MiMo",
  "opencode-zen": "OpenCode Zen",
  "opencode-go": "OpenCode Go",
  "google-ai-studio": "Google AI Studio",
  custom: "自定义兼容端点",
};

const MODALITY_OPTIONS = [
  { id: "text", label: "文本" },
  { id: "image", label: "图片" },
] as const;

const REASONING_OPTIONS = ["none", "minimal", "low", "medium", "high", "xhigh"] as const;

function presetLabel(id: string, fallback: string): string {
  return PRESET_DISPLAY_NAMES[id] ?? fallback;
}

function visibleDestinations(preset: Preset): Preset["destinations"] {
  if (preset.id === "deepseek") {
    return preset.destinations
      .filter((item) => item.id !== "api-v1")
      .map((item) => ({
        ...item,
        name: item.id === "anthropic" ? "Anthropic 协议" : "OpenAI 协议",
      }));
  }
  if (preset.id === "mimo") {
    return preset.destinations.map((item) => ({
      ...item,
      name:
        item.id === "api"
          ? "标准 · OpenAI"
          : item.id === "anthropic"
            ? "标准 · Anthropic"
            : item.id === "token-plan"
              ? "Token Plan · OpenAI"
              : "Token Plan · Anthropic",
    }));
  }
  if (preset.id === "opencode-go") {
    return preset.destinations.map((item) => ({
      ...item,
      name: item.id === "inference" ? "Inference 入口" : "Zen Go 入口",
    }));
  }
  return preset.destinations;
}

const isKind = (value: string): value is Create["kind"] => kinds.some((kind) => kind === value);
const isProtocol = (value: string): value is Protocol => Object.hasOwn(protocols, value);

export function ProvidersPage() {
  const client = useQueryClient();
  const { prompt: session, updatePrompt } = useAuthSession();

  const providers = useQuery({
    queryKey: ["providers"],
    queryFn: ({ signal }) => api<Provider[]>("/api/providers", { signal }),
  });
  const presets = useQuery({
    queryKey: ["presets"],
    queryFn: ({ signal }) => api<Preset[]>("/api/providers/presets", { signal }),
  });
  const chatgpt = useQuery({
    queryKey: ["chatgpt"],
    queryFn: ({ signal }) => api<ChatGPTStatus>("/api/chatgpt", { signal }),
    refetchInterval: (query) => (query.state.data?.flow_state === "pending" ? 2000 : 15000),
  });

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [modelSearch, setModelSearch] = useState("");
  const [editingProvider, setEditingProvider] = useState<Provider | "new" | null>(null);
  const [keyTarget, setKeyTarget] = useState<Provider | null>(null);
  const [deletingProvider, setDeletingProvider] = useState<Provider | null>(null);
  const [clearingKey, setClearingKey] = useState<Provider | null>(null);
  const [logoutOpen, setLogoutOpen] = useState(false);
  const [callbackUrl, setCallbackUrl] = useState("");

  const [editingModel, setEditingModel] = useState<Model | "new" | null>(null);
  const [resettingModel, setResettingModel] = useState<Model | null>(null);
  const [deletingModel, setDeletingModel] = useState<Model | null>(null);
  const [notice, setNotice] = useState("");

  const allProviders = providers.data ?? [];
  const activeProvider =
    allProviders.find((item) => item.id === selectedId) ?? allProviders[0] ?? null;

  const models = useQuery({
    queryKey: ["models", activeProvider?.id ?? "none"],
    queryFn: ({ signal }) =>
      api<Model[]>("/api/models" + queryString({ provider_id: activeProvider?.id }), { signal }),
    enabled: !!activeProvider,
  });

  const invalidate = async () => {
    await Promise.all(
      ["providers", "models", "overview", "chatgpt", "harness"].map((key) =>
        client.invalidateQueries({ queryKey: [key] }),
      ),
    );
  };

  const refreshModels = useMutation({
    mutationFn: (provider: Provider) =>
      api<Model[]>(`/api/providers/${encodeURIComponent(provider.id)}/models/refresh`, {
        method: "POST",
      }),
    onSuccess: async (list, provider) => {
      setNotice(`${provider.name} 已同步 ${list.length} 个模型。`);
      await invalidate();
    },
  });

  const removeProvider = useMutation({
    mutationFn: (provider: Provider) =>
      api<void>(`/api/providers/${encodeURIComponent(provider.id)}`, { method: "DELETE" }),
    onSuccess: async () => {
      setDeletingProvider(null);
      setNotice("已删除提供商。");
      await invalidate();
    },
  });

  const clearApiKey = useMutation({
    mutationFn: (provider: Provider) =>
      api<Provider>(`/api/providers/${encodeURIComponent(provider.id)}/api-key`, {
        method: "DELETE",
      }),
    onSuccess: async () => {
      setClearingKey(null);
      setNotice("已清除 API Key。");
      await invalidate();
    },
  });

  const chatgptLogin = useMutation({
    mutationFn: async (method: NonNullable<LoginRequest["method"]>) => {
      updatePrompt(null);
      setCallbackUrl("");
      setNotice("");
      const result = await api<LoginStarted>("/api/chatgpt/login", {
        method: "POST",
        body: { method, open_browser: method === "browser" } satisfies LoginRequest,
      });
      client.setQueryData(["chatgpt"], result.status);
      updatePrompt({ method, prompt: result });
      return result.status.provider_id;
    },
    onSuccess: async (providerId) => {
      if (providerId) setSelectedId(providerId);
      await invalidate();
    },
  });

  const chatgptCallback = useMutation({
    mutationFn: async () => {
      const value = callbackUrl.trim();
      setCallbackUrl("");
      await api<ChatGPTStatus>("/api/chatgpt/callback", {
        method: "POST",
        body: { callback_url: value } satisfies components["schemas"]["CallbackRequest"],
      });
    },
    onSettled: invalidate,
  });

  const chatgptAction = useMutation({
    mutationFn: async (action: "cancel" | "logout") => {
      await api<ChatGPTStatus>(`/api/chatgpt/${action}`, { method: "POST" });
      updatePrompt(null);
      setCallbackUrl("");
      setLogoutOpen(false);
      setNotice(action === "logout" ? "已登出 ChatGPT 订阅。" : "");
    },
    onSettled: invalidate,
  });

  const toggleVisible = useMutation({
    mutationFn: ({ model, visible }: { model: Model; visible: boolean }) =>
      api<Model>("/api/models/manual", {
        method: "PATCH",
        body: {
          route_id: model.route_id,
          metadata: { visible },
        } satisfies components["schemas"]["ManualMetadataInput"],
      }),
    onSuccess: invalidate,
  });

  const resetModel = useMutation({
    mutationFn: (model: Model) =>
      api<Model>("/api/models/clear-overrides", {
        method: "POST",
        body: {
          route_id: model.route_id,
          source: Object.keys(model.sources.manual).length ? "manual" : "static",
          fields: null,
        } satisfies components["schemas"]["ClearOverridesInput"],
      }),
    onSuccess: async () => {
      setResettingModel(null);
      setNotice("已恢复默认元数据。");
      await invalidate();
    },
  });

  const removeModel = useMutation({
    mutationFn: (model: Model) =>
      api<void>("/api/models" + queryString({ route_id: model.route_id }), { method: "DELETE" }),
    onSuccess: async () => {
      setDeletingModel(null);
      setNotice("已删除模型路由。");
      await invalidate();
    },
  });

  const keyword = modelSearch.trim().toLowerCase();
  const filteredModels = (models.data ?? []).filter((item) => {
    if (!keyword) return true;
    return (
      item.display_name.toLowerCase().includes(keyword) ||
      item.native_model_id.toLowerCase().includes(keyword) ||
      item.route_id.toLowerCase().includes(keyword)
    );
  });

  const isChatGPT = activeProvider?.kind === "chatgpt";
  const gptStatus = chatgpt.data;
  const gptPending = gptStatus?.flow_state === "pending";
  const activePrompt = gptPending ? session?.prompt : null;

  return (
    <Flex direction="column" gap="5">
      <ErrorNotice
        error={
          providers.error ||
          presets.error ||
          models.error ||
          refreshModels.error ||
          removeProvider.error ||
          clearApiKey.error ||
          chatgptLogin.error ||
          chatgptCallback.error ||
          chatgptAction.error ||
          toggleVisible.error ||
          resetModel.error ||
          removeModel.error
        }
      />

      {providers.isPending ? (
        <Loading />
      ) : !allProviders.length ? (
        <EmptyState
          title="还没有提供商"
          description="添加 OpenAI、ChatGPT 订阅、DeepSeek、Google AI Studio 或自定义兼容端点。"
          action={
            <button
              type="button"
              className="btn-primary"
              disabled={!presets.data}
              onClick={() => setEditingProvider("new")}
            >
              <Plus size={15} />
              添加提供商
            </button>
          }
        />
      ) : (
        <div className="workspace-grid">
          {/* Left Provider Rail (Flat, No Box) */}
          <aside className="provider-rail">
            <div className="provider-list" role="listbox" aria-label="提供商列表">
              {allProviders.map((provider) => {
                const isSelected = activeProvider?.id === provider.id;
                const ready =
                  provider.kind === "chatgpt"
                    ? Boolean(gptStatus?.logged_in && !gptStatus.needs_reauth)
                    : provider.kind === "custom"
                      ? true
                      : provider.has_api_key;
                const needsAttention =
                  provider.kind === "chatgpt"
                    ? !ready
                    : provider.kind !== "custom" && !provider.has_api_key;
                return (
                  <button
                    key={provider.id}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    className={`provider-item${isSelected ? " active" : ""}`}
                    onClick={() => {
                      setSelectedId(provider.id);
                      setModelSearch("");
                      setNotice("");
                    }}
                  >
                    <Flex align="center" gap="2" style={{ minWidth: 0 }}>
                      <ProviderIcon kind={provider.kind} size={17} />
                      <span className="provider-item-name">{provider.name}</span>
                    </Flex>
                    {needsAttention ? (
                      <Tooltip content={provider.kind === "chatgpt" ? "未登录" : "未配置 API Key"}>
                        <AlertCircle size={14} color="var(--f-warn)" style={{ flexShrink: 0 }} />
                      </Tooltip>
                    ) : ready ? (
                      <span className="status-dot ok" />
                    ) : null}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              className="btn-primary"
              style={{ width: "100%" }}
              disabled={!presets.data}
              onClick={() => setEditingProvider("new")}
            >
              <Plus size={14} />
              添加提供商
            </button>
          </aside>

          {/* Right Workspace: Selected Provider Info + Its Models */}
          {activeProvider && (
            <div className="detail-column">
              {/* Provider Header */}
              <Flex direction="column" gap="3">
                <Flex justify="between" align="start" gap="4" wrap="wrap">
                  <Flex align="start" gap="3" style={{ minWidth: 0, flex: "1 1 320px" }}>
                    <Box pt="1">
                      <ProviderIcon kind={activeProvider.kind} size={24} />
                    </Box>
                    <Flex direction="column" gap="2" style={{ minWidth: 0, flex: 1 }}>
                      <Flex align="center" gap="2" wrap="wrap">
                        <Heading as="h1" size="5" weight="bold">
                          {activeProvider.name}
                        </Heading>
                        {isChatGPT ? (
                          <StatusBadge
                            tone={
                              gptStatus?.logged_in && !gptStatus.needs_reauth
                                ? "good"
                                : gptPending || gptStatus?.needs_reauth
                                  ? "warn"
                                  : "neutral"
                            }
                          >
                            {gptPending
                              ? "等待授权"
                              : gptStatus?.needs_reauth
                                ? "需重新登录"
                                : gptStatus?.logged_in
                                  ? "已登录"
                                  : "未登录"}
                          </StatusBadge>
                        ) : (
                          <>
                            <StatusBadge
                              tone={
                                activeProvider.has_api_key
                                  ? "good"
                                  : activeProvider.kind === "custom"
                                    ? "neutral"
                                    : "warn"
                              }
                            >
                              {activeProvider.has_api_key
                                ? "已配置 Key"
                                : activeProvider.kind === "custom"
                                  ? "免 Key"
                                  : "未配置 Key"}
                            </StatusBadge>
                            <StatusBadge tone="neutral">
                              {protocols[activeProvider.protocol]}
                            </StatusBadge>
                          </>
                        )}
                      </Flex>
                      {isChatGPT ? (
                        <Text size="2" color="gray">
                          {gptStatus?.account_label || "ChatGPT 订阅 · OpenAI Responses"}
                        </Text>
                      ) : (
                        <CopyablePill value={activeProvider.base_url} />
                      )}
                    </Flex>
                  </Flex>

                  <Flex gap="2" wrap="wrap" style={{ flexShrink: 0 }}>
                    <button
                      type="button"
                      className="btn-yellow"
                      disabled={refreshModels.isPending}
                      onClick={() => {
                        setNotice("");
                        refreshModels.mutate(activeProvider);
                      }}
                    >
                      <RefreshCw
                        size={13}
                        className={refreshModels.isPending ? "spin" : undefined}
                      />
                      刷新模型
                    </button>

                    {isChatGPT ? (
                      <>
                        <button
                          type="button"
                          className={gptStatus?.logged_in ? "btn-sec" : "btn-primary"}
                          disabled={chatgptLogin.isPending || gptPending}
                          onClick={() => chatgptLogin.mutate("browser")}
                        >
                          <LogIn size={13} />
                          {gptStatus?.logged_in ? "重新授权" : "浏览器登录"}
                        </button>
                        <button
                          type="button"
                          className="btn-sec"
                          disabled={chatgptLogin.isPending || gptPending}
                          onClick={() => chatgptLogin.mutate("device")}
                        >
                          设备码
                        </button>
                        {gptPending && (
                          <button
                            type="button"
                            className="btn-sec"
                            onClick={() => chatgptAction.mutate("cancel")}
                          >
                            <Square size={12} />
                            取消
                          </button>
                        )}
                        {gptStatus?.logged_in && (
                          <button
                            type="button"
                            className="btn-sec"
                            onClick={() => setLogoutOpen(true)}
                          >
                            <LogOut size={13} />
                            登出
                          </button>
                        )}
                      </>
                    ) : (
                      <>
                        <button
                          type="button"
                          className={activeProvider.has_api_key ? "btn-sec" : "btn-primary"}
                          onClick={() => setKeyTarget(activeProvider)}
                        >
                          <KeyRound size={13} />
                          {activeProvider.has_api_key ? "更换 Key" : "配置 Key"}
                        </button>
                        <button
                          type="button"
                          className="btn-sec"
                          onClick={() => setEditingProvider(activeProvider)}
                        >
                          <Pencil size={13} />
                          编辑
                        </button>
                      </>
                    )}

                    <DropdownMenu.Root>
                      <DropdownMenu.Trigger>
                        <IconButton size="2" variant="soft" color="gray" aria-label="更多操作">
                          <MoreHorizontal size={15} />
                        </IconButton>
                      </DropdownMenu.Trigger>
                      <DropdownMenu.Content align="end">
                        {!isChatGPT && activeProvider.has_api_key && (
                          <>
                            <DropdownMenu.Item
                              onClick={() => {
                                clearApiKey.reset();
                                setClearingKey(activeProvider);
                              }}
                            >
                              清除 API Key
                            </DropdownMenu.Item>
                            <DropdownMenu.Separator />
                          </>
                        )}
                        <DropdownMenu.Item
                          color="red"
                          onClick={() => {
                            removeProvider.reset();
                            setDeletingProvider(activeProvider);
                          }}
                        >
                          <Trash2 size={14} />
                          删除提供商
                        </DropdownMenu.Item>
                      </DropdownMenu.Content>
                    </DropdownMenu.Root>
                  </Flex>
                </Flex>

                {notice && (
                  <Text size="2" color="gray" role="status">
                    {notice}
                  </Text>
                )}

                {isChatGPT && gptStatus?.error && (
                  <Callout.Root color="amber" size="1">
                    <Callout.Text>{gptStatus.error}</Callout.Text>
                  </Callout.Root>
                )}

                {isChatGPT && gptPending && (
                  <Flex direction="column" gap="3" pt="2">
                    {activePrompt ? (
                      <Flex align="center" gap="4" wrap="wrap">
                        <Link
                          href={activePrompt.authorization_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          size="2"
                        >
                          打开授权页面 <ExternalLink size={12} />
                        </Link>
                        {activePrompt.user_code && (
                          <Text size="2">
                            设备码：<Code size="3">{activePrompt.user_code}</Code>
                          </Text>
                        )}
                      </Flex>
                    ) : (
                      <Text size="2" color="amber">
                        正在等待授权完成，或点击“取消”重新发起。
                      </Text>
                    )}
                    {activePrompt && session?.method === "browser" && (
                      <form
                        onSubmit={(event) => {
                          event.preventDefault();
                          chatgptCallback.mutate();
                        }}
                      >
                        <Flex gap="2" align="end" wrap="wrap">
                          <div style={{ flex: "1 1 300px", maxWidth: 460 }}>
                            <TextField.Root
                              type="password"
                              autoComplete="off"
                              value={callbackUrl}
                              onChange={(event) => setCallbackUrl(event.target.value)}
                              placeholder="自动回调失败时可粘贴完整 localhost:1455 回调地址…"
                              aria-label="浏览器回调地址"
                            />
                          </div>
                          <button
                            type="submit"
                            className="btn-sec"
                            disabled={!callbackUrl.trim() || chatgptCallback.isPending}
                          >
                            提交回调
                          </button>
                        </Flex>
                      </form>
                    )}
                  </Flex>
                )}
              </Flex>

              <hr className="section-divider" />

              {/* Models Section Directly Under Selected Provider */}
              <Flex direction="column" gap="3">
                <Flex justify="between" align="center" gap="3" wrap="wrap">
                  <Flex align="center" gap="3" style={{ flex: "1 1 240px" }}>
                    <Heading as="h2" size="3" weight="medium">
                      模型（{models.data?.length ?? 0}）
                    </Heading>
                    <div style={{ flex: "1 1 180px", maxWidth: 260 }}>
                      <TextField.Root
                        size="2"
                        value={modelSearch}
                        onChange={(event) => setModelSearch(event.target.value)}
                        placeholder="搜索模型…"
                        aria-label="搜索模型"
                      >
                        <TextField.Slot>
                          <Search size={14} />
                        </TextField.Slot>
                      </TextField.Root>
                    </div>
                  </Flex>

                  <button
                    type="button"
                    className="btn-sec sm"
                    onClick={() => setEditingModel("new")}
                  >
                    <Plus size={14} />
                    添加静态模型
                  </button>
                </Flex>

                {models.isPending ? (
                  <Loading />
                ) : !models.data?.length ? (
                  <EmptyState
                    title="还没有模型"
                    description="点击上方「刷新模型」拉取目录，或手动添加静态模型。"
                  />
                ) : !filteredModels.length ? (
                  <EmptyState title="没有匹配的模型" />
                ) : (
                  <DataTable headers={["模型", "能力", "可见", ""]}>
                    {filteredModels.map((model) => {
                      const hasOverride =
                        Object.keys(model.sources.manual).length > 0 ||
                        Object.keys(model.sources.static).length > 0;
                      return (
                        <Table.Row key={model.route_id}>
                          <Table.RowHeaderCell>
                            <Flex direction="column" gap="1">
                              <Flex align="center" gap="2">
                                <Text weight="medium" size="2">
                                  {model.display_name}
                                </Text>
                                {model.sources.listed === false && (
                                  <Badge size="1" color="amber" variant="soft">
                                    上游未列出
                                  </Badge>
                                )}
                              </Flex>
                              <Text size="1" color="gray" className="mono">
                                {model.native_model_id}
                              </Text>
                            </Flex>
                          </Table.RowHeaderCell>

                          <Table.Cell>
                            <Flex gap="2" align="center" wrap="wrap">
                              <Tooltip
                                content={
                                  model.context_length
                                    ? `上下文上限 ${formatNumber(model.context_length)} tokens`
                                    : "上下文未知"
                                }
                              >
                                <Text size="2" color="gray" className="mono">
                                  {formatContext(model.context_length)}
                                </Text>
                              </Tooltip>
                              {model.protocol && model.protocol !== activeProvider.protocol && (
                                <Tooltip content="单模型出站协议覆盖">
                                  <Badge size="1" color="amber" variant="soft">
                                    {protocols[model.protocol]}
                                  </Badge>
                                </Tooltip>
                              )}
                              {model.input_modalities.includes("image") && (
                                <Badge size="1" color="gray" variant="soft">
                                  <ImageIcon size={11} />
                                  视觉
                                </Badge>
                              )}
                              {model.reasoning_levels.length > 0 && (
                                <Tooltip content={`档位：${model.reasoning_levels.join(" · ")}`}>
                                  <Badge size="1" color="gray" variant="soft">
                                    <Brain size={11} />
                                    推理
                                  </Badge>
                                </Tooltip>
                              )}
                            </Flex>
                          </Table.Cell>

                          <Table.Cell>
                            <Switch
                              size="1"
                              checked={model.visible}
                              disabled={toggleVisible.isPending}
                              aria-label={`切换 ${model.display_name} 可见性`}
                              onCheckedChange={(checked) =>
                                toggleVisible.mutate({ model, visible: checked })
                              }
                            />
                          </Table.Cell>

                          <Table.Cell>
                            <DropdownMenu.Root>
                              <DropdownMenu.Trigger>
                                <IconButton
                                  size="1"
                                  variant="ghost"
                                  color="gray"
                                  aria-label={`${model.display_name} 操作`}
                                >
                                  <MoreHorizontal size={15} />
                                </IconButton>
                              </DropdownMenu.Trigger>
                              <DropdownMenu.Content align="end">
                                <DropdownMenu.Item onClick={() => setEditingModel(model)}>
                                  <Pencil size={14} />
                                  编辑元数据
                                </DropdownMenu.Item>
                                {hasOverride && (
                                  <DropdownMenu.Item
                                    onClick={() => {
                                      resetModel.reset();
                                      setResettingModel(model);
                                    }}
                                  >
                                    <RotateCcw size={14} />
                                    恢复默认
                                  </DropdownMenu.Item>
                                )}
                                <DropdownMenu.Separator />
                                <DropdownMenu.Item
                                  color="red"
                                  onClick={() => {
                                    removeModel.reset();
                                    setDeletingModel(model);
                                  }}
                                >
                                  <Trash2 size={14} />
                                  删除路由
                                </DropdownMenu.Item>
                              </DropdownMenu.Content>
                            </DropdownMenu.Root>
                          </Table.Cell>
                        </Table.Row>
                      );
                    })}
                  </DataTable>
                )}
              </Flex>
            </div>
          )}
        </div>
      )}

      {editingProvider && presets.data && (
        <ProviderEditor
          provider={editingProvider === "new" ? null : editingProvider}
          presets={presets.data}
          hasChatGPT={allProviders.some((item) => item.kind === "chatgpt")}
          onClose={() => setEditingProvider(null)}
          onStartChatGPT={async (method) => {
            setEditingProvider(null);
            await chatgptLogin.mutateAsync(method);
          }}
          onSaved={async (savedMessage, createdId) => {
            setEditingProvider(null);
            if (createdId) setSelectedId(createdId);
            setNotice(savedMessage);
            await invalidate();
          }}
        />
      )}

      {keyTarget && (
        <KeyEditor
          provider={keyTarget}
          onClose={() => setKeyTarget(null)}
          onSaved={async (savedMessage) => {
            setKeyTarget(null);
            setNotice(savedMessage);
            await invalidate();
          }}
        />
      )}

      {editingModel && activeProvider && (
        <ModelEditor
          model={editingModel === "new" ? null : editingModel}
          providerId={activeProvider.id}
          providerKind={activeProvider.kind}
          providerProtocol={activeProvider.protocol}
          onClose={() => setEditingModel(null)}
          onSaved={async () => {
            setEditingModel(null);
            setNotice("模型元数据已保存。");
            await invalidate();
          }}
        />
      )}

      <ConfirmDialog
        open={!!deletingProvider}
        onOpenChange={(open) => {
          if (!open) setDeletingProvider(null);
        }}
        title={`删除「${deletingProvider?.name ?? ""}」？`}
        description="将同步清理此提供商的模型目录和凭据，历史请求记录保留。"
        confirmLabel="删除"
        pending={removeProvider.isPending}
        error={removeProvider.error}
        onConfirm={() => {
          if (deletingProvider) removeProvider.mutate(deletingProvider);
        }}
      />

      <ConfirmDialog
        open={!!clearingKey}
        onOpenChange={(open) => {
          if (!open) setClearingKey(null);
        }}
        title="清除 API Key？"
        description="清除后需重新配置才能调用需要认证的上游服务。"
        confirmLabel="清除"
        pending={clearApiKey.isPending}
        error={clearApiKey.error}
        onConfirm={() => {
          if (clearingKey) clearApiKey.mutate(clearingKey);
        }}
      />

      <ConfirmDialog
        open={logoutOpen}
        onOpenChange={setLogoutOpen}
        title="登出 ChatGPT 订阅？"
        description="将移除 Ferry 保存的授权令牌，不影响 Codex 自身登录。"
        confirmLabel="登出"
        pending={chatgptAction.isPending}
        error={chatgptAction.error}
        onConfirm={() => chatgptAction.mutate("logout")}
      />

      <ConfirmDialog
        open={!!resettingModel}
        onOpenChange={(open) => {
          if (!open) setResettingModel(null);
        }}
        title={`恢复「${resettingModel?.display_name ?? ""}」的默认元数据？`}
        description="将清除手动覆盖并重新使用上游发现或默认值。"
        confirmLabel="恢复默认"
        pending={resetModel.isPending}
        error={resetModel.error}
        onConfirm={() => {
          if (resettingModel) resetModel.mutate(resettingModel);
        }}
      />

      <ConfirmDialog
        open={!!deletingModel}
        onOpenChange={(open) => {
          if (!open) setDeletingModel(null);
        }}
        title={`删除「${deletingModel?.display_name ?? ""}」？`}
        description="若上游目录仍包含此模型，下次刷新时会重新添加。"
        confirmLabel="删除"
        pending={removeModel.isPending}
        error={removeModel.error}
        onConfirm={() => {
          if (deletingModel) removeModel.mutate(deletingModel);
        }}
      />
    </Flex>
  );
}

function ProviderEditor({
  provider,
  presets,
  hasChatGPT,
  onClose,
  onStartChatGPT,
  onSaved,
}: {
  provider: Provider | null;
  presets: Preset[];
  hasChatGPT: boolean;
  onClose: () => void;
  onStartChatGPT: (method: "browser" | "device") => Promise<void>;
  onSaved: (message: string, createdId?: string) => Promise<void>;
}) {
  const selectablePresets = presets.filter((item) => !(item.id === "chatgpt" && hasChatGPT));
  const initial =
    selectablePresets.find((item) => item.id === (provider?.kind ?? "openai")) ??
    selectablePresets[0];
  const initialKind: Create["kind"] =
    provider?.kind ??
    (initial?.id === "chatgpt" ||
    initial?.id === "openai" ||
    initial?.id === "deepseek" ||
    initial?.id === "mimo" ||
    initial?.id === "opencode-zen" ||
    initial?.id === "opencode-go" ||
    initial?.id === "google-ai-studio" ||
    initial?.id === "custom"
      ? initial.id
      : "openai");
  const [kind, setKind] = useState<Create["kind"]>(initialKind);
  const [name, setName] = useState(
    provider?.name ?? (initial ? presetLabel(initial.id, initial.name) : ""),
  );
  const [destination, setDestination] = useState(initial?.destinations[0]?.id ?? "");
  const [customUrl, setCustomUrl] = useState(provider?.base_url ?? "");
  const [protocol, setProtocol] = useState<Protocol>(
    provider?.protocol ?? initial?.default_protocol ?? "openai-chat",
  );
  const [apiKey, setApiKey] = useState("");
  const [startingOAuth, setStartingOAuth] = useState(false);

  const preset = presets.find((item) => item.id === kind);
  const isCustom = kind === "custom";
  const isChatGPT = kind === "chatgpt";
  const destChoices = preset ? visibleDestinations(preset) : [];
  const selectedDest = destChoices.find((item) => item.id === destination);
  const effectiveUrl = customUrl.trim() || selectedDest?.base_url || preset?.default_base_url || "";
  const showVariants = !provider && MEANINGFUL_VARIANTS.has(kind) && destChoices.length > 1;

  const save = useMutation({
    mutationFn: async () => {
      if (provider) {
        await api<Provider>(`/api/providers/${encodeURIComponent(provider.id)}`, {
          method: "PATCH",
          body: {
            name: name.trim(),
            base_url: effectiveUrl,
            protocol,
          } satisfies components["schemas"]["ProviderUpdate"],
        });
        return { message: "提供商已更新。", id: provider.id };
      }
      const created = await api<Provider>("/api/providers", {
        method: "POST",
        body: {
          kind,
          name: name.trim(),
          ...(destination && !customUrl.trim() ? { destination_id: destination } : {}),
          base_url: effectiveUrl,
          protocol,
        } satisfies Create,
      });
      const trimmedKey = apiKey.trim();
      setApiKey("");
      if (trimmedKey) {
        await api<Provider>(`/api/providers/${encodeURIComponent(created.id)}/api-key`, {
          method: "PUT",
          body: { api_key: trimmedKey } satisfies components["schemas"]["APIKeyInput"],
        });
        try {
          const refreshed = await api<Model[]>(
            `/api/providers/${encodeURIComponent(created.id)}/models/refresh`,
            { method: "POST" },
          );
          return {
            message: `已添加「${created.name}」并验证连通，发现 ${refreshed.length} 个模型。`,
            id: created.id,
          };
        } catch (err) {
          const detail = err instanceof Error ? err.message : "无法连接上游";
          return {
            message: `已添加「${created.name}」并保存 Key，但连通性验证失败：${detail}`,
            id: created.id,
          };
        }
      }
      return { message: `已添加「${created.name}」。`, id: created.id };
    },
    onSuccess: ({ message, id }) => onSaved(message, id),
  });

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

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !save.isPending && !startingOAuth) onClose();
      }}
    >
      <Dialog.Content maxWidth="480px">
        <Dialog.Title>{provider ? "编辑提供商" : "添加提供商"}</Dialog.Title>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!isChatGPT) save.mutate();
          }}
        >
          <Flex direction="column" gap="4" mt="3">
            <ErrorNotice error={save.error} />

            {!provider && (
              <Field label="提供商">
                <Select.Root value={kind} onValueChange={selectKind}>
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
              <>
                {showVariants && preset && (
                  <Field label="接入入口">
                    {destChoices.length <= 3 ? (
                      <SegmentedControl.Root
                        value={destination}
                        onValueChange={(value) => {
                          const next = destChoices.find((item) => item.id === value);
                          if (next) {
                            setDestination(value);
                            setCustomUrl("");
                            setProtocol(next.protocol);
                          }
                        }}
                      >
                        {destChoices.map((item) => (
                          <SegmentedControl.Item key={item.id} value={item.id}>
                            {item.name}
                          </SegmentedControl.Item>
                        ))}
                      </SegmentedControl.Root>
                    ) : (
                      <Select.Root
                        value={destination}
                        onValueChange={(value) => {
                          const next = destChoices.find((item) => item.id === value);
                          if (next) {
                            setDestination(value);
                            setCustomUrl("");
                            setProtocol(next.protocol);
                          }
                        }}
                      >
                        <Select.Trigger aria-label="接入入口" />
                        <Select.Content position="popper">
                          {destChoices.map((item) => (
                            <Select.Item key={item.id} value={item.id}>
                              {item.name}
                            </Select.Item>
                          ))}
                        </Select.Content>
                      </Select.Root>
                    )}
                  </Field>
                )}

                <Field label="显示名称">
                  <TextField.Root
                    required
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    aria-label="显示名称"
                  />
                </Field>

                {!provider && (
                  <Field label={isCustom ? "API Key（可选）" : "API Key"}>
                    <TextField.Root
                      type="password"
                      autoComplete="new-password"
                      placeholder={isCustom ? "本地免鉴权服务可留空" : "sk-...（可稍后配置）"}
                      value={apiKey}
                      onChange={(event) => setApiKey(event.target.value)}
                      aria-label="API Key"
                    />
                  </Field>
                )}

                {isCustom ? (
                  <>
                    <Field label="服务地址">
                      <TextField.Root
                        required
                        type="url"
                        placeholder="https://example.com/v1"
                        value={customUrl}
                        onChange={(event) => setCustomUrl(event.target.value)}
                        aria-label="服务地址"
                      />
                    </Field>
                    <Field label="出站协议">
                      <Select.Root
                        value={protocol}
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
                  </>
                ) : (
                  <Disclosure label="高级设置（默认使用官方地址与协议）" defaultOpen={!!provider}>
                    <Flex direction="column" gap="3">
                      <Field label="服务地址" hint="留空使用官方默认地址">
                        <TextField.Root
                          type="url"
                          placeholder={selectedDest?.base_url || preset?.default_base_url || ""}
                          value={customUrl}
                          onChange={(event) => setCustomUrl(event.target.value)}
                          aria-label="自定义服务地址"
                        />
                      </Field>
                      {kind !== "google-ai-studio" && (
                        <Field label="出站协议">
                          <Select.Root
                            value={protocol}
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
                      )}
                    </Flex>
                  </Disclosure>
                )}

                <Flex justify="end" gap="2" mt="2">
                  <button
                    type="button"
                    className="btn-sec"
                    disabled={save.isPending}
                    onClick={onClose}
                  >
                    取消
                  </button>
                  <button
                    type="submit"
                    className="btn-primary"
                    disabled={save.isPending || !name.trim() || !effectiveUrl}
                  >
                    {save.isPending ? "保存中…" : provider ? "保存" : "添加"}
                  </button>
                </Flex>
              </>
            )}
          </Flex>
        </form>
      </Dialog.Content>
    </Dialog.Root>
  );
}

function KeyEditor({
  provider,
  onClose,
  onSaved,
}: {
  provider: Provider;
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
}) {
  const [key, setKey] = useState("");
  const save = useMutation({
    mutationFn: async () => {
      const value = key.trim();
      setKey("");
      await api<Provider>(`/api/providers/${encodeURIComponent(provider.id)}/api-key`, {
        method: "PUT",
        body: { api_key: value } satisfies components["schemas"]["APIKeyInput"],
      });
      try {
        const refreshed = await api<Model[]>(
          `/api/providers/${encodeURIComponent(provider.id)}/models/refresh`,
          { method: "POST" },
        );
        return `API Key 已保存并验证，发现 ${refreshed.length} 个模型。`;
      } catch (err) {
        const detail = err instanceof Error ? err.message : "无法连接上游";
        return `API Key 已保存，但连通性验证失败：${detail}`;
      }
    },
    onSuccess: (message) => onSaved(message),
  });

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !save.isPending) onClose();
      }}
    >
      <Dialog.Content maxWidth="420px">
        <Dialog.Title>{provider.has_api_key ? "更换 API Key" : "配置 API Key"}</Dialog.Title>
        <Dialog.Description size="2" color="gray" mb="3">
          {provider.name}
        </Dialog.Description>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <Flex direction="column" gap="4">
            <ErrorNotice error={save.error} />
            <Field label="API Key">
              <TextField.Root
                required
                type="password"
                autoComplete="new-password"
                placeholder="输入 API Key"
                value={key}
                onChange={(event) => setKey(event.target.value)}
                aria-label="API Key"
              />
            </Field>
            <Flex justify="end" gap="2">
              <button type="button" className="btn-sec" onClick={onClose} disabled={save.isPending}>
                取消
              </button>
              <button
                type="submit"
                className="btn-primary"
                disabled={save.isPending || !key.trim()}
              >
                {save.isPending ? "保存并验证中…" : "保存并验证"}
              </button>
            </Flex>
          </Flex>
        </form>
      </Dialog.Content>
    </Dialog.Root>
  );
}

function ModelEditor({
  model,
  providerId,
  providerKind,
  providerProtocol,
  onClose,
  onSaved,
}: {
  model: Model | null;
  providerId: string;
  providerKind: Provider["kind"];
  providerProtocol: Protocol;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [nativeId, setNativeId] = useState(model?.native_model_id ?? "");
  const [displayName, setDisplayName] = useState(model?.display_name ?? "");
  const [context, setContext] = useState(model?.context_length?.toString() ?? "");
  const [protocolOverride, setProtocolOverride] = useState<Protocol | "">(model?.protocol ?? "");
  const [modalities, setModalities] = useState<string[]>(
    model ? [...model.input_modalities] : ["text"],
  );
  const [reasoning, setReasoning] = useState<string[]>(model ? [...model.reasoning_levels] : []);
  const [visible, setVisible] = useState(model?.visible ?? true);
  const [priority, setPriority] = useState(model?.priority.toString() ?? "0");
  const [dirty, setDirty] = useState<Set<MetadataField>>(new Set());

  const markDirty = (field: MetadataField) => setDirty((previous) => new Set(previous).add(field));

  const toggleItem = (
    list: string[],
    value: string,
    setter: (next: string[]) => void,
    field: MetadataField,
  ) => {
    const next = list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
    setter(next);
    markDirty(field);
  };

  const save = useMutation({
    mutationFn: async () => {
      const metadata: Metadata = {};
      if (!model || dirty.has("display_name")) metadata.display_name = displayName.trim() || null;
      if (!model || dirty.has("context_length"))
        metadata.context_length = context.trim() ? Number(context) : null;
      if (!model || dirty.has("protocol")) metadata.protocol = protocolOverride || null;
      if (!model || dirty.has("input_modalities"))
        metadata.input_modalities = modalities.length ? modalities : ["text"];
      if (!model || dirty.has("reasoning_levels")) metadata.reasoning_levels = reasoning;
      if (!model || dirty.has("visible")) metadata.visible = visible;
      if (!model || dirty.has("priority")) metadata.priority = Number(priority);

      if (model) {
        await api<Model>("/api/models/manual", {
          method: "PATCH",
          body: {
            route_id: model.route_id,
            metadata,
          } satisfies components["schemas"]["ManualMetadataInput"],
        });
      } else {
        await api<Model[]>("/api/models/static", {
          method: "POST",
          body: {
            provider_id: providerId,
            native_model_id: nativeId.trim(),
            metadata,
          } satisfies components["schemas"]["StaticModelInput"],
        });
      }
    },
    onSuccess: onSaved,
  });

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !save.isPending) onClose();
      }}
    >
      <Dialog.Content maxWidth="480px">
        <Dialog.Title>{model ? "编辑模型" : "添加静态模型"}</Dialog.Title>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <Flex direction="column" gap="4" mt="3">
            <ErrorNotice error={save.error} />

            {!model && (
              <Field label="模型 ID">
                <TextField.Root
                  required
                  placeholder="例如 gemini-2.5-pro"
                  value={nativeId}
                  onChange={(event) => setNativeId(event.target.value)}
                  aria-label="模型 ID"
                />
              </Field>
            )}

            <Field label="显示名称">
              <TextField.Root
                value={displayName}
                placeholder={nativeId || "留空使用模型 ID"}
                onChange={(event) => {
                  setDisplayName(event.target.value);
                  markDirty("display_name");
                }}
                aria-label="显示名称"
              />
            </Field>

            <Grid columns="2" gap="3">
              <Field label="上下文长度">
                <TextField.Root
                  type="number"
                  min="1"
                  step="1"
                  placeholder="留空为未知"
                  value={context}
                  onChange={(event) => {
                    setContext(event.target.value);
                    markDirty("context_length");
                  }}
                  aria-label="上下文长度"
                />
              </Field>
              <Field label="排序优先级">
                <TextField.Root
                  type="number"
                  step="1"
                  required
                  value={priority}
                  onChange={(event) => {
                    setPriority(event.target.value);
                    markDirty("priority");
                  }}
                  aria-label="排序优先级"
                />
              </Field>
            </Grid>

            {providerKind !== "chatgpt" && (
              <Field label="出站协议覆盖" hint="默认继承提供商协议，多协议聚合接口可按模型指定">
                <Select.Root
                  value={protocolOverride || "__inherit__"}
                  onValueChange={(value) => {
                    if (value === "__inherit__") {
                      setProtocolOverride("");
                      markDirty("protocol");
                    } else if (isProtocol(value)) {
                      setProtocolOverride(value);
                      markDirty("protocol");
                    }
                  }}
                >
                  <Select.Trigger aria-label="出站协议覆盖" />
                  <Select.Content position="popper">
                    <Select.Item value="__inherit__">
                      继承提供商（{protocols[providerProtocol]}）
                    </Select.Item>
                    {Object.keys(protocols)
                      .filter(isProtocol)
                      .map((value) => (
                        <Select.Item key={value} value={value}>
                          {protocols[value]}
                        </Select.Item>
                      ))}
                  </Select.Content>
                </Select.Root>
              </Field>
            )}

            <Field label="输入模态">
              <div className="chip-group">
                {MODALITY_OPTIONS.map((item) => {
                  const active = modalities.includes(item.id);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`chip-toggle${active ? " active" : ""}`}
                      onClick={() =>
                        toggleItem(modalities, item.id, setModalities, "input_modalities")
                      }
                    >
                      {active && <Check size={12} />}
                      {item.label}
                    </button>
                  );
                })}
              </div>
            </Field>

            <Field label="推理档位">
              <div className="chip-group">
                {REASONING_OPTIONS.map((level) => {
                  const active = reasoning.includes(level);
                  return (
                    <button
                      key={level}
                      type="button"
                      className={`chip-toggle${active ? " active" : ""}`}
                      onClick={() => toggleItem(reasoning, level, setReasoning, "reasoning_levels")}
                    >
                      {active && <Check size={12} />}
                      {level}
                    </button>
                  );
                })}
              </div>
            </Field>

            <Flex justify="between" align="center">
              <Text size="2" weight="medium">
                向客户端展示
              </Text>
              <Switch
                checked={visible}
                onCheckedChange={(checked) => {
                  setVisible(checked);
                  markDirty("visible");
                }}
              />
            </Flex>

            <Flex justify="end" gap="2" mt="2">
              <button type="button" className="btn-sec" disabled={save.isPending} onClick={onClose}>
                取消
              </button>
              <button
                type="submit"
                className="btn-primary"
                disabled={
                  save.isPending || !nativeId.trim() || (model !== null && dirty.size === 0)
                }
              >
                {save.isPending ? "保存中…" : "保存"}
              </button>
            </Flex>
          </Flex>
        </form>
      </Dialog.Content>
    </Dialog.Root>
  );
}
