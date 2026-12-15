import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Flex } from "@radix-ui/themes";
import { api } from "../../api/client";
import { providersQuery } from "../../api/queries";
import { ConfirmDialog, EmptyState, ErrorNotice, Loading, WorkSurface } from "../../components/ui";
import { ChatGPTLogoutDialog } from "./auth/ChatGPTControls";
import { useChatGPTAuth } from "./auth/useChatGPTAuth";
import { ModelConfirmDialogs, ProviderModelCatalog } from "./models/ModelCatalog";
import { useModelCatalog } from "./models/useModelCatalog";
import { ProviderEditor } from "./ProviderEditor";
import { ProviderHeader } from "./ProviderHeader";
import { ProviderMenu, ProviderRail } from "./ProviderRail";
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
  const [editor, setEditor] = useState<{ kind: Provider["kind"]; provider?: Provider } | null>(
    null,
  );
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
      setEditor(null);
      setSelectedId(null);
      setNotice("已删除提供商。");
      await invalidate();
    },
  });

  function requestDelete(provider: Provider) {
    removeProvider.reset();
    setDeletingProvider(provider);
  }

  const hasChatGPT = allProviders.some((provider) => provider.kind === "chatgpt");
  const addProvider = (
    <ProviderMenu
      presets={presets.data?.filter((preset) => preset.id !== "chatgpt" || !hasChatGPT) ?? []}
      onChoose={(kind) => catalog.editor.guard(() => setEditor({ kind }))}
    />
  );

  return (
    <Flex direction="column" gap="5">
      <ErrorNotice
        error={
          providers.error ||
          presets.error ||
          catalog.models.error ||
          refreshModels.error ||
          auth.error ||
          catalog.mutationError
        }
      />

      <WorkSurface>
        {providers.isPending ? (
          <Loading />
        ) : !allProviders.length ? (
          <EmptyState
            title="还没有提供商"
            description="添加 OpenAI、ChatGPT 订阅、DeepSeek、Google AI Studio 或自定义兼容端点。"
            action={addProvider}
          />
        ) : (
          <div className="providers-workspace">
            <ProviderRail
              providers={allProviders}
              selectedId={activeProvider?.id ?? ""}
              chatgpt={auth.status}
              addProvider={addProvider}
              onSelect={(id) => {
                if (id === activeProvider?.id) return;
                catalog.editor.guard(() => {
                  setSelectedId(id);
                  setNotice("");
                });
              }}
            />

            {activeProvider && (
              <div className="provider-directory" key={activeProvider.id}>
                <ProviderHeader
                  provider={activeProvider}
                  auth={auth}
                  notice={notice}
                  refreshing={refreshModels.isPending}
                  onRefresh={() =>
                    catalog.editor.guard(() => {
                      setNotice("");
                      refreshModels.mutate(activeProvider);
                    })
                  }
                  onEdit={() =>
                    catalog.editor.guard(() =>
                      setEditor({ kind: activeProvider.kind, provider: activeProvider }),
                    )
                  }
                  onDelete={() => catalog.editor.guard(() => requestDelete(activeProvider))}
                />

                <ProviderModelCatalog
                  key={activeProvider.id}
                  catalog={catalog}
                  provider={activeProvider}
                />
              </div>
            )}
          </div>
        )}
      </WorkSurface>
      {editor && (
        <ProviderEditor
          provider={editor.provider ?? null}
          kind={editor.kind}
          preset={presets.data?.find((preset) => preset.id === editor.kind)}
          onClose={() => setEditor(null)}
          onDelete={requestDelete}
          onConnectionSaved={(id) => {
            setSelectedId(id);
            void invalidate();
          }}
          onStartChatGPT={(method) => {
            setEditor(null);
            auth.login.mutate(method);
          }}
          onSaved={async (savedMessage, id) => {
            setEditor(null);
            setSelectedId(id);
            setNotice(savedMessage);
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

      <ChatGPTLogoutDialog auth={auth} />
      <ModelConfirmDialogs catalog={catalog} />
    </Flex>
  );
}
