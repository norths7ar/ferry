import { useEffect, useState, type ReactNode } from "react";
import {
  Box,
  Callout,
  Flex,
  Grid,
  Heading,
  Select,
  Table,
  Text,
  TextArea,
  TextField,
} from "@radix-ui/themes";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, Eye, Plus, RefreshCw, RotateCcw, Trash2 } from "lucide-react";

import { api, queryString } from "../api/client";
import type { components } from "../api/schema";
import { ClientIcon } from "../components/BrandIcons";
import {
  CopyablePill,
  DataTable,
  Disclosure,
  EmptyState,
  ErrorNotice,
  Field,
  Loading,
  StatusBadge,
} from "../components/ui";

type Model = components["schemas"]["ModelView"];
type Provider = components["schemas"]["ProviderView"];
type Status = components["schemas"]["HarnessStatus"];
type Preview = components["schemas"]["HarnessPreview"];
type Result = components["schemas"]["HarnessResult"];
type CodexOptions = components["schemas"]["CodexOptions"];
type Role = components["schemas"]["RoleProjection"];
type Client = "codex" | "dsh";
type Operation = "apply" | "restore";
type ReviewedPlan = { preview: Preview; target?: string; options?: CodexOptions };

type StoredDraft = {
  target: string;
  model: string;
  subagentModel: string;
  roles: (Role & { key: string })[];
};

const DRAFT_PREFIX = "ferry.harness.draft.v1.";

function loadDraft(client: Client): StoredDraft {
  try {
    const raw = window.localStorage.getItem(DRAFT_PREFIX + client);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<StoredDraft>;
      return {
        target: typeof parsed.target === "string" ? parsed.target : "",
        model: typeof parsed.model === "string" ? parsed.model : "",
        subagentModel: typeof parsed.subagentModel === "string" ? parsed.subagentModel : "",
        roles: Array.isArray(parsed.roles) ? parsed.roles : [],
      };
    }
  } catch {
    // Ignore invalid storage entries.
  }
  return { target: "", model: "", subagentModel: "", roles: [] };
}

function saveDraft(client: Client, draft: StoredDraft): void {
  try {
    window.localStorage.setItem(DRAFT_PREFIX + client, JSON.stringify(draft));
  } catch {
    // Ignore storage quota errors.
  }
}

const reasonLabels: Record<string, string> = {
  recovery_required: "上次操作中断，请先预览恢复回滚到操作前。",
  recovery_conflict: "中断后配置又被外部修改，拒绝自动覆盖。",
  target_changed: "客户端已切换配置存储，请先恢复原存储。",
  unmanaged_configuration: "检测到 Ferry 配置但缺少恢复记录，拒绝覆盖。",
  unmanaged_provider: "存在未由当前 Ferry 托管的同名连接，拒绝覆盖。",
  unowned_conflict: "存在未由当前 Ferry 托管的同名连接，拒绝覆盖。",
  unmanaged_file: "目标文件已存在且未受托管，拒绝覆盖。",
  managed_file_changed: "Ferry 生成的文件已被外部手动修改，拒绝覆盖或恢复。",
  managed_field_changed: "Ferry 托管字段已被外部手动修改，拒绝覆盖或恢复。",
  invalid_config: "客户端配置文件格式损坏，请先修复。",
  snapshot_unavailable: "无法读取受保护的恢复记录。",
  profile_override: "当前 Codex profile 覆盖了路由设置。",
  client_busy: "客户端正在写入配置，请稍后重试。",
};

const fieldLabels: Record<string, string> = {
  model: "主模型",
  model_provider: "模型提供商",
  model_catalog_json: "模型目录文件",
  "model_providers.ferry.name": "连接名称",
  "model_providers.ferry.base_url": "网关地址",
  "model_providers.ferry.wire_api": "连接协议",
  "model_providers.ferry.requires_openai_auth": "使用客户端自带登录",
  "agents.default_subagent_model": "默认子代理模型",
  models: "模型候选目录",
  "interrupted operation": "中断操作",
};

function fieldLabel(field: string): string {
  if (fieldLabels[field]) return fieldLabels[field];
  if (field.includes("providers.ferry")) return "Ferry 提供商配置";
  const role = /^agents\.([^.]+)(?:\.(config_file|description))?$/.exec(field);
  if (role) {
    const suffix =
      role[2] === "config_file" ? "配置文件" : role[2] === "description" ? "说明" : "模型配置";
    return `角色 ${role[1]} · ${suffix}`;
  }
  return field;
}

function ValueSummary({ value }: { value: unknown }): ReactNode {
  if (value === null || value === undefined) return <Text color="gray">—</Text>;
  if (typeof value === "boolean") return <Text>{value ? "是" : "否"}</Text>;
  if (typeof value === "string" || typeof value === "number") {
    return <Text style={{ overflowWrap: "anywhere" }}>{String(value)}</Text>;
  }
  if (Array.isArray(value)) {
    return <Text color="gray">共 {value.length} 项</Text>;
  }
  if (typeof value === "object") {
    return (
      <Flex direction="column" gap="1">
        {Object.entries(value).map(([key, item]) => (
          <Flex key={key} gap="2" wrap="wrap">
            <Text size="1" color="gray">
              {fieldLabels[key] ?? key}：
            </Text>
            <ValueSummary value={item} />
          </Flex>
        ))}
      </Flex>
    );
  }
  return null;
}

function ModelSelect({
  label,
  value,
  models,
  providers,
  onChange,
  disabled,
  optional = false,
}: {
  label: string;
  value: string;
  models: Model[];
  providers: Provider[];
  onChange: (value: string) => void;
  disabled: boolean;
  optional?: boolean;
}) {
  return (
    <Select.Root
      value={value || "__none__"}
      onValueChange={(next) => onChange(next === "__none__" ? "" : next)}
      disabled={disabled}
    >
      <Select.Trigger aria-label={label} style={{ width: "100%" }} />
      <Select.Content position="popper">
        <Select.Item value="__none__">{optional ? "不设置" : "选择模型"}</Select.Item>
        {models.map((model) => (
          <Select.Item key={model.route_id} value={model.route_id}>
            {model.display_name} ·{" "}
            {providers.find((provider) => provider.id === model.provider_id)?.name ??
              model.provider_id}
          </Select.Item>
        ))}
      </Select.Content>
    </Select.Root>
  );
}

function ClientPanel({
  client,
  models,
  providers,
}: {
  client: Client;
  models: Model[];
  providers: Provider[];
}) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<StoredDraft>(() => loadDraft(client));
  const [reviewed, setReviewed] = useState<ReviewedPlan | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [formError, setFormError] = useState<Error | null>(null);

  useEffect(() => {
    saveDraft(client, draft);
  }, [client, draft]);

  const targetDir = draft.target.trim() || undefined;
  const statusKey = ["harness", client, targetDir ?? "default"];
  const status = useQuery({
    queryKey: statusKey,
    queryFn: ({ signal }) =>
      api<Status>(`/api/harness/${client}${queryString({ target_dir: targetDir })}`, { signal }),
  });

  const previewMutation = useMutation({
    mutationFn: async (operation: Operation): Promise<ReviewedPlan> => {
      const options: CodexOptions | undefined =
        client === "codex" && operation === "apply"
          ? {
              model: draft.model,
              default_subagent_model: draft.subagentModel || null,
              roles: draft.roles.map(({ name: roleName, model: roleModel, description }) => ({
                name: roleName.trim(),
                model: roleModel,
                description: description.trim(),
              })),
            }
          : undefined;
      const body =
        client === "codex"
          ? ({
              target_dir: targetDir,
              operation,
              ...(options ? { options } : {}),
            } satisfies components["schemas"]["CodexPreviewInput"])
          : ({
              target_dir: targetDir,
              operation,
            } satisfies components["schemas"]["DshPreviewInput"]);
      const preview = await api<Preview>(`/api/harness/${client}/preview`, {
        method: "POST",
        body,
      });
      return { preview, target: targetDir, options };
    },
    onSuccess: (plan) => {
      setReviewed(plan);
      setMessage(null);
    },
  });

  const applyMutation = useMutation({
    mutationFn: async (plan: ReviewedPlan) => {
      const body = {
        target_dir: plan.target,
        revision: plan.preview.revision,
        ...(plan.options ? { options: plan.options } : {}),
      };
      return api<Result>(`/api/harness/${client}/${plan.preview.operation}`, {
        method: "POST",
        body,
      });
    },
    onSuccess: (result) => {
      queryClient.setQueryData(statusKey, result.status);
      setReviewed(null);
      setMessage(
        result.operation === "apply"
          ? result.changed
            ? "接入配置已应用。"
            : "配置已是最新，无需写入。"
          : result.changed
            ? "已恢复客户端配置。"
            : "没有需要恢复的配置。",
      );
    },
    onError: () => setReviewed(null),
  });

  const busy = previewMutation.isPending || applyMutation.isPending || status.isFetching;

  function patchDraft(patch: Partial<StoredDraft>) {
    setReviewed(null);
    setMessage(null);
    setFormError(null);
    previewMutation.reset();
    applyMutation.reset();
    setDraft((current) => ({ ...current, ...patch }));
  }

  function requestPreview(operation: Operation) {
    setReviewed(null);
    setMessage(null);
    setFormError(null);
    previewMutation.reset();
    applyMutation.reset();
    if (operation === "apply" && client === "codex") {
      if (!draft.model || !models.some((candidate) => candidate.route_id === draft.model)) {
        setFormError(new Error("请先选择主模型。"));
        return;
      }
      const names = new Set<string>();
      for (const role of draft.roles) {
        const roleName = role.name.trim();
        if (!/^[A-Za-z][A-Za-z0-9_-]*$/.test(roleName) || !role.model || !role.description.trim()) {
          setFormError(new Error("请完善角色名称（字母开头）、模型与说明。"));
          return;
        }
        if (names.has(roleName.toLowerCase())) {
          setFormError(new Error("角色名称不能重复。"));
          return;
        }
        names.add(roleName.toLowerCase());
      }
    }
    previewMutation.mutate(operation);
  }

  const actionLabels = { create: "新建", update: "更新", delete: "删除", unchanged: "无变化" };

  const clientMeta: Record<Client, { title: string; subtitle: string }> = {
    codex: { title: "Codex", subtitle: "OpenAI Codex CLI" },
    dsh: { title: "DSH", subtitle: "DeepSeek Harness" },
  };

  return (
    <div className="detail-column">
      {/* Client Header (matches Providers header language) */}
      <Flex justify="between" align="start" gap="4" wrap="wrap">
        <Flex align="start" gap="3" style={{ minWidth: 0, flex: "1 1 320px" }}>
          <Box pt="1">
            <ClientIcon client={client} size={24} />
          </Box>
          <Flex direction="column" gap="2" style={{ minWidth: 0, flex: 1 }}>
            <Flex align="center" gap="2" wrap="wrap">
              <Heading as="h1" size="5" weight="bold">
                {clientMeta[client].title}
              </Heading>
              {status.data ? (
                <>
                  <StatusBadge tone={status.data.configured ? "good" : "neutral"}>
                    {status.data.configured ? "已接入" : "未接入"}
                  </StatusBadge>
                  {status.data.managed && <StatusBadge tone="good">Ferry 托管</StatusBadge>}
                  {status.data.conflict && <StatusBadge tone="bad">存在冲突</StatusBadge>}
                  {status.data.drift && !status.data.conflict && (
                    <StatusBadge tone="warn">配置漂移</StatusBadge>
                  )}
                </>
              ) : (
                <Text size="2" color="gray">
                  检查状态中…
                </Text>
              )}
            </Flex>
            {status.data?.config_path ? (
              <CopyablePill value={status.data.config_path} />
            ) : (
              <Text size="2" color="gray">
                {clientMeta[client].subtitle}
              </Text>
            )}
          </Flex>
        </Flex>

        <button
          type="button"
          className="btn-sec"
          disabled={status.isFetching}
          onClick={() => {
            void status.refetch();
          }}
        >
          <RefreshCw size={13} className={status.isFetching ? "spin" : undefined} />
          重新检查
        </button>
      </Flex>

      {status.data?.detail && (
        <Callout.Root color={status.data.conflict ? "red" : "amber"} size="1">
          <Callout.Icon>
            <AlertTriangle size={15} />
          </Callout.Icon>
          <Callout.Text>
            {status.data.code && reasonLabels[status.data.code]
              ? reasonLabels[status.data.code]
              : status.data.detail}
          </Callout.Text>
        </Callout.Root>
      )}
      <ErrorNotice error={status.error} />

      <hr className="section-divider" />

      {client === "codex" && (
        <Flex direction="column" gap="4">
          <Grid columns={{ initial: "1", sm: "2" }} gap="4">
            <Field label="主模型">
              <ModelSelect
                label="Codex 主模型"
                value={draft.model}
                models={models}
                providers={providers}
                disabled={busy}
                onChange={(next) => patchDraft({ model: next })}
              />
            </Field>
            <Field label="默认子代理模型（可选）">
              <ModelSelect
                label="Codex 默认子代理模型"
                value={draft.subagentModel}
                models={models}
                providers={providers}
                disabled={busy}
                optional
                onChange={(next) => patchDraft({ subagentModel: next })}
              />
            </Field>
          </Grid>

          {!models.length && (
            <Text size="2" color="gray">
              暂无可用文本模型，请先在「提供商与模型」页刷新目录。
            </Text>
          )}

          <Disclosure
            label={`自定义命名角色（可选${draft.roles.length ? ` · ${draft.roles.length}` : ""}）`}
            defaultOpen={draft.roles.length > 0}
          >
            <Flex direction="column" gap="3">
              {draft.roles.map((role, index) => (
                <Flex
                  key={role.key}
                  direction="column"
                  gap="3"
                  pb="3"
                  style={{ borderBottom: "1px solid var(--f-border)" }}
                >
                  <Flex justify="between" align="center">
                    <Text size="2" weight="medium">
                      角色 {index + 1}
                    </Text>
                    <button
                      type="button"
                      className="btn-sec sm danger"
                      disabled={busy}
                      onClick={() =>
                        patchDraft({
                          roles: draft.roles.filter((item) => item.key !== role.key),
                        })
                      }
                    >
                      <Trash2 size={13} />
                      移除
                    </button>
                  </Flex>
                  <Grid columns={{ initial: "1", sm: "2" }} gap="3">
                    <Field label="角色名称">
                      <TextField.Root
                        placeholder="researcher"
                        value={role.name}
                        disabled={busy}
                        onChange={(event) =>
                          patchDraft({
                            roles: draft.roles.map((item) =>
                              item.key === role.key ? { ...item, name: event.target.value } : item,
                            ),
                          })
                        }
                      />
                    </Field>
                    <Field label="模型">
                      <ModelSelect
                        label={`角色 ${index + 1} 模型`}
                        value={role.model}
                        models={models}
                        providers={providers}
                        disabled={busy}
                        onChange={(next) =>
                          patchDraft({
                            roles: draft.roles.map((item) =>
                              item.key === role.key ? { ...item, model: next } : item,
                            ),
                          })
                        }
                      />
                    </Field>
                  </Grid>
                  <Field label="职责说明">
                    <TextArea
                      placeholder="简述该角色用途"
                      value={role.description}
                      disabled={busy}
                      onChange={(event) =>
                        patchDraft({
                          roles: draft.roles.map((item) =>
                            item.key === role.key
                              ? { ...item, description: event.target.value }
                              : item,
                          ),
                        })
                      }
                    />
                  </Field>
                </Flex>
              ))}
              <div>
                <button
                  type="button"
                  className="btn-sec sm"
                  disabled={busy}
                  onClick={() =>
                    patchDraft({
                      roles: [
                        ...draft.roles,
                        { key: crypto.randomUUID(), name: "", model: "", description: "" },
                      ],
                    })
                  }
                >
                  <Plus size={13} />
                  添加角色
                </button>
              </div>
            </Flex>
          </Disclosure>
        </Flex>
      )}

      <Disclosure label="覆盖默认配置目录" defaultOpen={!!draft.target}>
        <Field label="客户端根目录" hint="留空使用默认目录">
          <TextField.Root
            placeholder="例如 C:\Users\you\.codex"
            value={draft.target}
            disabled={busy}
            onChange={(event) => patchDraft({ target: event.target.value })}
          />
        </Field>
      </Disclosure>

      <ErrorNotice error={formError ?? previewMutation.error ?? applyMutation.error} />
      {message && (
        <Callout.Root color="green" size="1">
          <Callout.Icon>
            <Check size={15} />
          </Callout.Icon>
          <Callout.Text>{message}</Callout.Text>
        </Callout.Root>
      )}

      <Flex gap="2" wrap="wrap">
        <button
          type="button"
          className="btn-green"
          disabled={busy}
          onClick={() => requestPreview("apply")}
        >
          <Eye size={14} />
          {previewMutation.isPending && previewMutation.variables === "apply"
            ? "生成预览…"
            : "预览接入"}
        </button>
        <button
          type="button"
          className="btn-sec"
          disabled={busy}
          onClick={() => requestPreview("restore")}
        >
          <RotateCcw size={14} />
          {previewMutation.isPending && previewMutation.variables === "restore"
            ? "生成预览…"
            : "预览恢复"}
        </button>
      </Flex>

      {reviewed && (
        <>
          <hr className="section-divider" />
          <Flex direction="column" gap="3">
            <Heading as="h3" size="3" weight="medium">
              {reviewed.preview.operation === "restore" ? "恢复预览" : "变更预览"}
            </Heading>
            {!reviewed.preview.files.length ? (
              <EmptyState title="没有需要变更的文件" />
            ) : (
              reviewed.preview.files.map((file) => (
                <Box key={file.path}>
                  <Flex align="center" gap="2" mb="2">
                    <StatusBadge tone={file.action === "delete" ? "warn" : "neutral"}>
                      {actionLabels[file.action]}
                    </StatusBadge>
                    <Text size="2" className="mono" color="gray">
                      {file.path}
                    </Text>
                  </Flex>
                  {file.changes.length > 0 && (
                    <Box style={{ maxHeight: 300, overflow: "auto" }}>
                      <DataTable headers={["配置项", "动作", "内容"]}>
                        {file.changes.map((change, index) => (
                          <Table.Row key={`${change.field}-${index}`}>
                            <Table.Cell>
                              <Text size="2" weight="medium">
                                {fieldLabel(change.field)}
                              </Text>
                            </Table.Cell>
                            <Table.Cell>
                              <Text size="2" color="gray">
                                {change.operation === "set" ? "写入" : "撤销托管"}
                              </Text>
                            </Table.Cell>
                            <Table.Cell>
                              {change.operation === "remove" ? (
                                <Text size="2" color="gray">
                                  恢复原值
                                </Text>
                              ) : (
                                <ValueSummary value={change.value} />
                              )}
                            </Table.Cell>
                          </Table.Row>
                        ))}
                      </DataTable>
                    </Box>
                  )}
                </Box>
              ))
            )}

            <Flex gap="2" pt="2">
              <button
                type="button"
                className={reviewed.preview.operation === "restore" ? "btn-primary" : "btn-green"}
                disabled={busy || !reviewed.preview.files.length}
                onClick={() => applyMutation.mutate(reviewed)}
              >
                <Check size={14} />
                {applyMutation.isPending
                  ? "写入中…"
                  : reviewed.preview.operation === "restore"
                    ? "确认恢复"
                    : "确认应用"}
              </button>
              <button
                type="button"
                className="btn-sec"
                disabled={busy}
                onClick={() => setReviewed(null)}
              >
                取消
              </button>
            </Flex>
          </Flex>
        </>
      )}
    </div>
  );
}

const CLIENTS: { id: Client; label: string }[] = [
  { id: "codex", label: "Codex" },
  { id: "dsh", label: "DSH" },
];

function ClientRailItem({
  client,
  label,
  selected,
  onSelect,
}: {
  client: Client;
  label: string;
  selected: boolean;
  onSelect: () => void;
}) {
  const status = useQuery({
    queryKey: ["harness", client, "default"],
    queryFn: ({ signal }) => api<Status>(`/api/harness/${client}`, { signal }),
  });

  const dotClass = status.data?.conflict
    ? "bad"
    : status.data?.drift
      ? "warn"
      : status.data?.configured
        ? "ok"
        : "idle";

  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      className={`provider-item${selected ? " active" : ""}`}
      onClick={onSelect}
    >
      <Flex align="center" gap="2" style={{ minWidth: 0 }}>
        <ClientIcon client={client} size={18} />
        <span className="provider-item-name">{label}</span>
      </Flex>
      <span className={`status-dot ${dotClass}`} />
    </button>
  );
}

export function HarnessPage() {
  const [selectedClient, setSelectedClient] = useState<Client>("codex");
  const models = useQuery({
    queryKey: ["models"],
    queryFn: ({ signal }) => api<Model[]>("/api/models", { signal }),
  });
  const providers = useQuery({
    queryKey: ["providers"],
    queryFn: ({ signal }) => api<Provider[]>("/api/providers", { signal }),
  });

  const available = (models.data ?? [])
    .filter(
      (model) =>
        model.visible &&
        model.input_modalities.includes("text") &&
        (providers.data ?? []).some((provider) => provider.id === model.provider_id),
    )
    .sort(
      (left, right) =>
        right.priority - left.priority || left.route_id.localeCompare(right.route_id),
    );

  return (
    <Flex direction="column" gap="5">
      <ErrorNotice error={models.error ?? providers.error} />
      {models.isPending || providers.isPending ? (
        <Loading />
      ) : (
        <div className="workspace-grid">
          <aside className="provider-rail" aria-label="客户端列表">
            <div className="provider-list" role="listbox" aria-label="支持接入的客户端">
              {CLIENTS.map((item) => (
                <ClientRailItem
                  key={item.id}
                  client={item.id}
                  label={item.label}
                  selected={selectedClient === item.id}
                  onSelect={() => setSelectedClient(item.id)}
                />
              ))}
            </div>
          </aside>

          <ClientPanel
            key={selectedClient}
            client={selectedClient}
            models={available}
            providers={providers.data ?? []}
          />
        </div>
      )}
    </Flex>
  );
}
