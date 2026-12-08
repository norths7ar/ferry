import { Flex, Heading, TextField } from "@radix-ui/themes";
import { Plus, Search } from "lucide-react";
import { ConfirmDialog, EmptyState, Loading } from "../../../components/ui";
import type { Provider } from "../types";
import { ModelEditor } from "./ModelEditor";
import { ProviderModels } from "./ProviderModels";
import { hasOverrides, overrideLabel } from "./model-requests";
import type { ModelCatalog } from "./useModelCatalog";

export function ProviderModelCatalog({
  catalog,
  provider,
}: {
  catalog: ModelCatalog;
  provider: Provider;
}) {
  const { models, filtered, search, setSearch, setEditing, setDeleting, visibility, remove } =
    catalog;

  return (
    <Flex direction="column" gap="3">
      <Flex justify="between" align="center" gap="3" wrap="wrap">
        <Flex align="center" gap="3" className="provider-model-toolbar">
          <Heading as="h2" size="3" weight="medium">
            模型（{models.data?.length ?? 0}）
          </Heading>
          <div className="provider-model-search">
            <TextField.Root
              size="2"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="搜索模型…"
              aria-label="搜索模型"
            >
              <TextField.Slot>
                <Search size={14} />
              </TextField.Slot>
            </TextField.Root>
          </div>
        </Flex>
        <button type="button" className="btn-sec sm" onClick={() => setEditing("new")}>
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
      ) : !filtered.length ? (
        <EmptyState title="没有匹配的模型" />
      ) : (
        <ProviderModels
          models={filtered}
          provider={provider}
          visibilityPending={visibility.isPending}
          onVisibilityChange={(model, visible) => visibility.mutate({ model, visible })}
          onEdit={setEditing}
          onDelete={(model) => {
            remove.reset();
            setDeleting(model);
          }}
        />
      )}
    </Flex>
  );
}

export function ModelEditorDialog({
  catalog,
  provider,
}: {
  catalog: ModelCatalog;
  provider: Provider | null;
}) {
  const { editing, setEditing, setResetting, reset, finishEdit } = catalog;
  if (!editing || !provider) return null;
  const model = editing === "new" ? null : editing;

  return (
    <ModelEditor
      model={model}
      providerId={provider.id}
      providerKind={provider.kind}
      providerProtocol={provider.protocol}
      resetLabel={model && hasOverrides(model) ? `清除${overrideLabel(model)}` : undefined}
      onReset={() => {
        if (model) {
          reset.reset();
          setResetting(model);
        }
      }}
      onClose={() => setEditing(null)}
      onSaved={finishEdit}
    />
  );
}

export function ModelConfirmDialogs({ catalog }: { catalog: ModelCatalog }) {
  const { resetting, setResetting, deleting, setDeleting, reset, remove } = catalog;

  return (
    <>
      <ConfirmDialog
        open={!!resetting}
        onOpenChange={(open) => {
          if (!open) setResetting(null);
        }}
        title={
          resetting
            ? `清除「${resetting.display_name}」的${overrideLabel(resetting)}？`
            : "清除元数据覆盖？"
        }
        description="清除后将按剩余来源的优先级重新合并元数据。"
        confirmLabel="清除"
        pending={reset.isPending}
        error={reset.error}
        onConfirm={() => {
          if (resetting) reset.mutate(resetting);
        }}
      />

      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(open) => {
          if (!open) setDeleting(null);
        }}
        title={`删除「${deleting?.display_name ?? ""}」？`}
        description="若上游目录仍包含此模型，下次刷新时会重新添加。"
        confirmLabel="删除"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() => {
          if (deleting) remove.mutate(deleting);
        }}
      />
    </>
  );
}
