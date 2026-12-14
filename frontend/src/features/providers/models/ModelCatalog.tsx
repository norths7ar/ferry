import { useState } from "react";
import { Flex, Heading, TextField } from "@radix-ui/themes";
import { Plus, Search } from "lucide-react";
import { ConfirmDialog, EmptyState, Loading } from "../../../components/ui";
import type { Model, Provider } from "../types";
import { ModelEditor } from "./ModelEditor";
import { ProviderModels } from "./ProviderModels";
import { hasOverrides, overrideFields, overrideLabel } from "./model-requests";
import type { ModelCatalog } from "./useModelCatalog";

export function ProviderModelCatalog({
  catalog,
  provider,
}: {
  catalog: ModelCatalog;
  provider: Provider;
}) {
  const { models, setEditing, setDeleting, visibility, remove } = catalog;
  const [search, setSearch] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const keyword = search.trim().toLowerCase();
  const matches = (models.data ?? []).filter((model) =>
    [model.display_name, model.native_model_id, model.route_id].some((value) =>
      value.toLowerCase().includes(keyword),
    ),
  );
  const visible = matches.filter((model) => model.visible);
  const filtered = showAll ? matches : visible;
  const hidden = filtered.filter((model) => !model.visible);

  function changeVisibility(targets: Model[], show: boolean) {
    visibility.mutate({
      provider_id: provider.id,
      action: show ? "show" : "hide",
      route_ids: targets.map((model) => model.route_id),
    });
  }

  return (
    <Flex direction="column" gap="3">
      <Flex justify="between" align="center" gap="3" wrap="wrap">
        <Flex align="center" gap="3" className="provider-model-toolbar">
          <Heading as="h2" size="3" weight="medium">
            模型目录
          </Heading>
          <div className="provider-model-search">
            <TextField.Root
              type="search"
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

      {!!models.data?.length && (
        <Flex justify="between" align="center" gap="2" wrap="wrap">
          <div className="chip-group" role="group" aria-label="模型可见性筛选">
            <button
              type="button"
              className={`chip-toggle${showAll ? "" : " active"}`}
              aria-pressed={!showAll}
              onClick={() => setShowAll(false)}
            >
              可见 {visible.length}
            </button>
            <button
              type="button"
              className={`chip-toggle${showAll ? " active" : ""}`}
              aria-pressed={showAll}
              onClick={() => setShowAll(true)}
            >
              全部 {matches.length}
            </button>
          </div>
          <Flex align="center" gap="2" wrap="wrap">
            {showAll && (
              <button
                type="button"
                className="btn-sec sm"
                disabled={!hidden.length || visibility.isPending}
                onClick={() => changeVisibility(hidden, true)}
              >
                {keyword ? "显示匹配项" : "全部显示"}（{hidden.length}）
              </button>
            )}
            <button
              type="button"
              className="btn-sec sm"
              disabled={!visible.length || visibility.isPending}
              onClick={() => changeVisibility(visible, false)}
            >
              {keyword ? "隐藏匹配项" : "全部隐藏"}（{visible.length}）
            </button>
            {provider.kind === "openai" && models.data.some((model) => model.sources.listed) && (
              <button
                type="button"
                className="btn-sec sm"
                disabled={visibility.isPending}
                onClick={() => {
                  visibility.reset();
                  setConfirming(true);
                }}
              >
                恢复推荐
              </button>
            )}
          </Flex>
        </Flex>
      )}

      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`恢复「${provider.name}」的推荐模型？`}
        description="将按推荐规则重新选择此提供商的可见模型。所有当前发现的模型都会参与，包括搜索结果以外的模型。手动选择将被覆盖。"
        confirmLabel="恢复推荐"
        pending={visibility.isPending}
        error={visibility.error}
        onConfirm={() =>
          visibility.mutate(
            { provider_id: provider.id, action: "recommend", route_ids: [] },
            {
              onSuccess: () => {
                setConfirming(false);
                setSearch("");
                setShowAll(false);
              },
            },
          )
        }
      />

      {models.isPending ? (
        <Loading />
      ) : !models.data?.length ? (
        <EmptyState
          title="还没有模型"
          description="点击上方「刷新模型」拉取目录，或手动添加静态模型。"
        />
      ) : !filtered.length ? (
        <EmptyState
          title={
            matches.length
              ? keyword
                ? "匹配的模型均已隐藏"
                : "当前没有可见模型"
              : "没有匹配的模型"
          }
          action={
            matches.length > 0 && (
              <button type="button" className="btn-sec sm" onClick={() => setShowAll(true)}>
                查看全部（{matches.length}）
              </button>
            )
          }
        />
      ) : (
        <ProviderModels
          models={filtered}
          provider={provider}
          visibilityPending={visibility.isPending}
          onVisibilityChange={(model, show) => changeVisibility([model], show)}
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
        description={
          resetting ? `以下字段将重新按其余来源取值：${overrideFields(resetting)}。` : ""
        }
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
