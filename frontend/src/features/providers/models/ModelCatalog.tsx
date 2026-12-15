import { useLayoutEffect, useRef, useState } from "react";
import { Plus, Search, ListChecks, X, RotateCcw } from "lucide-react";
import "./models.css";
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
  const { editing, openEditor, guard } = catalog.editor;
  const { models, visibility, remove, reset } = catalog;
  const [batch, pick] = useState<string[] | null>(null);
  const [retained, retain] = useState<string[]>([]);
  const list = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (editing)
      list.current?.querySelector(".inspectorWrap")?.scrollIntoView({ block: "nearest" });
  }, [editing]);
  const [keyword, search] = useState("");
  const [all, setAll] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const query = keyword.trim().toLowerCase();
  const matches = (models.data ?? []).filter((model) =>
    [model.display_name, model.native_model_id, model.public_id].some((value) =>
      value.toLowerCase().includes(query),
    ),
  );
  const visible = matches.filter((model) => model.visible);
  const rows = all ? matches : matches.filter((m) => m.visible || retained.includes(m.route_id));
  const targets = batch ? rows.filter((m) => batch.includes(m.route_id)) : rows;
  const shown = targets.filter((m) => m.visible).length;
  const selected = editing === "new" ? null : editing;
  function open(item: Model | "new") {
    guard(() => {
      pick(null);
      openEditor(
        (item === "new" ? editing === "new" : item.route_id === selected?.route_id) ? null : item,
      );
    });
  }
  function changeView(next: boolean, q: string) {
    if (next === all && q === keyword) return;
    guard(() => {
      retain([]);
      setAll(next);
      search(q);
      if (batch) pick([]);
      list.current?.scrollTo(0, 0);
    });
  }
  function toggle(items: Model[], show: boolean) {
    const ids = items.filter((m) => m.visible !== show).map((m) => m.route_id);
    guard(() => {
      if (!all && !show) retain((prev) => [...new Set([...prev, ...ids])]);
      visibility.mutate(
        { provider_id: provider.id, action: show ? "show" : "hide", route_ids: ids },
        { onSuccess: () => pick(null) },
      );
    });
  }
  const panel = editing && (
    <div
      className="inspectorWrap"
      onKeyDown={(e) => {
        if (e.key === "Escape" && !e.defaultPrevented) guard();
      }}
    >
      <ModelEditor
        key={selected?.route_id ?? "new"}
        model={selected}
        providerId={provider.id}
        providerKind={provider.kind}
        providerProtocol={provider.protocol}
        onClose={() => guard()}
        onDirty={catalog.editor.markDirty}
        onSaving={catalog.editor.setSaving}
        onSaved={async (show) => {
          if (!selected) {
            if (keyword || all === show) retain([]);
            search("");
            setAll(!show);
            list.current?.scrollTo(0, 0);
          }
          await catalog.finishEdit();
        }}
        onDelete={() => {
          if (selected) {
            remove.reset();
            catalog.setDeleting(selected);
          }
        }}
        resetLabel={
          selected && hasOverrides(selected)
            ? "清除" + overrideLabel({ model: selected })
            : undefined
        }
        onReset={(field) => {
          if (selected) {
            reset.reset();
            catalog.setResetting({ model: selected, field });
          }
        }}
      />
    </div>
  );
  return (
    <div className="model-catalog">
      <div className="directoryTools">
        <div className="views">
          {[false, true].map((v) => (
            <button key={String(v)} aria-pressed={all === v} onClick={() => changeView(v, keyword)}>
              {v ? "全部" : "可见"} <small>{v ? matches.length : visible.length}</small>
            </button>
          ))}
        </div>
        <label>
          <Search size={16} />
          <input
            type="search"
            aria-label="搜索模型"
            placeholder="搜索名称或模型 ID"
            value={keyword}
            onChange={(e) => changeView(all, e.target.value)}
          />
        </label>
        <button
          className="btn-sec"
          onClick={() =>
            guard(() => {
              pick(batch ? null : []);
            })
          }
        >
          {batch ? <X size={16} /> : <ListChecks size={16} />}
          {batch ? "取消批量" : "批量管理"}
        </button>
        <button className="btn-sec accent" onClick={() => open("new")}>
          <Plus size={17} />
          添加静态模型
        </button>
      </div>
      {(batch || keyword.trim()) && (
        <div className="bulk">
          {batch ? (
            <label>
              <input
                type="checkbox"
                disabled={!rows.length}
                onChange={(e) => pick(e.target.checked ? rows.map((m) => m.route_id) : [])}
                checked={!!rows.length && targets.length === rows.length}
              />
              全选 · 已选 {targets.length}
            </label>
          ) : (
            <span>匹配 {rows.length} 项</span>
          )}
          {all && (
            <button
              disabled={visibility.isPending || shown === targets.length}
              onClick={() => toggle(targets, true)}
            >
              显示 {targets.length - shown}
            </button>
          )}
          <button disabled={visibility.isPending || !shown} onClick={() => toggle(targets, false)}>
            隐藏 {shown}
          </button>
          {provider.kind === "openai" && models.data?.some((m) => m.sources.listed) && (
            <button
              disabled={visibility.isPending}
              onClick={() =>
                guard(() => {
                  visibility.reset();
                  setConfirming(true);
                })
              }
            >
              <RotateCcw size={14} />
              恢复推荐
            </button>
          )}
        </div>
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
                search("");
                retain([]);
                pick(null);
                setAll(false);
              },
            },
          )
        }
      />

      <div className="modelList" ref={list}>
        <div className="modelRow headings">
          <span>{batch ? "选择" : "可见"}</span>
          <div>
            模型<span>模型 ID</span>
          </div>
          <span>上下文</span>
          <span>能力</span>

          <span />
        </div>

        {!selected && panel}
        {models.isPending ? (
          <Loading />
        ) : !models.data?.length ? (
          <EmptyState title="还没有模型" description="刷新模型以拉取目录，或手动添加静态模型。" />
        ) : !rows.length ? (
          <EmptyState
            title={matches.length ? "匹配的模型均已隐藏" : "没有匹配的模型"}
            action={
              <button type="button" className="btn-sec" onClick={() => changeView(true, "")}>
                查看全部
              </button>
            }
          />
        ) : (
          <ProviderModels
            models={rows}
            provider={provider}
            batch={batch}
            all={all}
            editing={selected}
            panel={panel}
            visibilityPending={visibility.isPending}
            onVisibilityChange={(m, show) => toggle([m], show)}
            onEdit={open}
            onChoose={(id) => {
              if (batch) pick(batch.includes(id) ? batch.filter((x) => x !== id) : [...batch, id]);
            }}
          />
        )}
      </div>
    </div>
  );
}
export function ModelConfirmDialogs({ catalog }: { catalog: ModelCatalog }) {
  const { resetting, setResetting, deleting, setDeleting, reset, remove } = catalog;
  const { editor } = catalog;
  return (
    <>
      <ConfirmDialog
        open={editor.confirmingDiscard}
        onOpenChange={(open) => {
          if (!open) editor.cancelDiscard();
        }}
        title="放弃尚未保存的修改？"
        description="当前模型的编辑内容将丢失。"
        confirmLabel="放弃修改"
        pending={editor.saving}
        onConfirm={editor.confirmDiscard}
      />
      <ConfirmDialog
        open={!!resetting}
        onOpenChange={(open) => {
          if (!open) setResetting(null);
        }}
        title={
          resetting
            ? `清除「${resetting.model.display_name}」的${overrideLabel(resetting)}？`
            : "清除元数据覆盖？"
        }
        description={
          resetting
            ? `以下字段将重新按其余来源取值：${overrideFields(resetting)}。${editor.dirty ? "尚未保存的编辑将丢失。" : ""}`
            : ""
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
