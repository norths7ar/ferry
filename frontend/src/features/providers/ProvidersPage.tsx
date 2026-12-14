import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Flex } from "@radix-ui/themes";
import { Plus } from "lucide-react";
import { api } from "../../api/client";
import { providersQuery } from "../../api/queries";
import { ConfirmDialog, EmptyState, ErrorNotice, Loading, WorkSurface } from "../../components/ui";
import { ChatGPTLogoutDialog } from "./auth/ChatGPTControls";
import { useChatGPTAuth } from "./auth/useChatGPTAuth";
import {
  ModelConfirmDialogs,
  ModelEditorDialog,
  ProviderModelCatalog,
} from "./models/ModelCatalog";
import { useModelCatalog } from "./models/useModelCatalog";
import { ProviderEditor } from "./ProviderEditor";
import { ProviderHeader } from "./ProviderHeader";
import { ProviderRail } from "./ProviderRail";
import {
  presetsQuery,
  providerPath,
  refreshProviderModels,
  useInvalidateProviderData,
} from "./provider-queries";
import type { Provider } from "./types";
import "./providers.css";

export function ProvidersPage() {
  const invalidate = useInvalidateProviderData();
  const providers = useQuery(providersQuery);
  const presets = useQuery(presetsQuery);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingProvider, setEditingProvider] = useState<Provider | "new" | null>(null);
  const [deletingProvider, setDeletingProvider] = useState<Provider | null>(null);
  const [notice, setNotice] = useState("");

  const allProviders = providers.data ?? [];
  const activeProvider =
    allProviders.find((item) => item.id === selectedId) ?? allProviders[0] ?? null;
  const auth = useChatGPTAuth(setSelectedId, setNotice);
  const catalog = useModelCatalog(activeProvider?.id, setNotice);

  const refreshModels = useMutation({
    mutationFn: (provider: Provider) => refreshProviderModels(provider.id),
    onSuccess: async (list, provider) => {
      setNotice(`${provider.name} 已同步 ${list.length} 个模型。`);
      await invalidate();
    },
  });

  const removeProvider = useMutation({
    mutationFn: (provider: Provider) => api<void>(providerPath(provider.id), { method: "DELETE" }),
    onSuccess: async () => {
      setDeletingProvider(null);
      setNotice("已删除提供商。");
      await invalidate();
    },
  });

  return (
    <Flex direction="column" gap="5">
      <ErrorNotice
        error={
          providers.error ||
          presets.error ||
          catalog.models.error ||
          refreshModels.error ||
          removeProvider.error ||
          auth.error ||
          catalog.mutationError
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
        <div className="providers-workspace">
          <ProviderRail
            providers={allProviders}
            selectedId={activeProvider?.id ?? ""}
            chatgpt={auth.status}
            canAdd={!!presets.data}
            onSelect={(id) => {
              setSelectedId(id);
              setNotice("");
            }}
            onAdd={() => setEditingProvider("new")}
          />

          {activeProvider && (
            <WorkSurface className="provider-work-surface">
              <ProviderHeader
                provider={activeProvider}
                auth={auth}
                notice={notice}
                refreshing={refreshModels.isPending}
                onRefresh={() => {
                  setNotice("");
                  refreshModels.mutate(activeProvider);
                }}
                onEdit={() => setEditingProvider(activeProvider)}
                onDelete={() => {
                  removeProvider.reset();
                  setDeletingProvider(activeProvider);
                }}
              />

              <hr className="section-divider" />
              <ProviderModelCatalog
                key={activeProvider.id}
                catalog={catalog}
                provider={activeProvider}
              />
            </WorkSurface>
          )}
        </div>
      )}

      {editingProvider && presets.data && (
        <ProviderEditor
          provider={editingProvider === "new" ? null : editingProvider}
          presets={presets.data}
          hasChatGPT={allProviders.some((item) => item.kind === "chatgpt")}
          onClose={() => setEditingProvider(null)}
          onConnectionSaved={(id) => {
            setSelectedId(id);
            void invalidate();
          }}
          onStartChatGPT={async (method) => {
            setEditingProvider(null);
            await auth.login.mutateAsync(method);
          }}
          onSaved={async (savedMessage, id) => {
            setEditingProvider(null);
            setSelectedId(id);
            setNotice(savedMessage);
            await invalidate();
          }}
        />
      )}

      <ModelEditorDialog catalog={catalog} provider={activeProvider} />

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

      <ChatGPTLogoutDialog auth={auth} />
      <ModelConfirmDialogs catalog={catalog} />
    </Flex>
  );
}
