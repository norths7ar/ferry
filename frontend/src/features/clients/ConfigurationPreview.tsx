import type { ReactNode } from "react";
import { Box, Dialog, Flex, Table, Text } from "@radix-ui/themes";
import { Check } from "lucide-react";

import type { components } from "../../api/schema";
import { DataTable, EmptyState, StatusBadge } from "../../components/ui";
import { clientNames } from "./client-config";

type Preview = components["schemas"]["HarnessPreview"];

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
  displayName: "显示名称",
  api: "连接协议",
  baseURL: "网关地址",
  generated_file: "生成的配置文件",
  removed_role: "角色配置文件",
  preserved_role: "角色配置文件",
  "interrupted operation": "中断操作",
};

const actionLabels = { create: "新建", update: "更新", delete: "删除", unchanged: "无变化" };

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
    return <Text className="harness-preview-value">{String(value)}</Text>;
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

export function ConfigurationPreview({
  preview,
  busy,
  onConfirm,
  onClose,
  onReturnFocus,
}: {
  preview: Preview;
  busy: boolean;
  onConfirm: () => void;
  onClose: () => void;
  onReturnFocus: () => void;
}) {
  const restoring = preview.operation === "restore";

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) onClose();
      }}
    >
      <Dialog.Content
        maxWidth="840px"
        aria-describedby={undefined}
        className="harness-preview"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          onReturnFocus();
        }}
      >
        <Dialog.Title>
          {clientNames[preview.client]} · {restoring ? "恢复原配置" : "接入变更预览"}
        </Dialog.Title>
        <Flex direction="column" gap="4">
          {!preview.files.length ? (
            <EmptyState title="没有需要变更的文件" />
          ) : (
            preview.files.map((file) => (
              <Box key={file.path} className="harness-preview-file">
                <Flex align="center" gap="2" mb="2" className="harness-preview-file-heading">
                  <StatusBadge tone={file.action === "delete" ? "warn" : "neutral"}>
                    {actionLabels[file.action]}
                  </StatusBadge>
                  <Text size="2" className="mono" color="gray">
                    {file.path}
                  </Text>
                </Flex>
                {file.changes.length > 0 && (
                  <Box className="harness-preview-changes">
                    <DataTable
                      headers={["配置项", "动作", "内容"]}
                      columnWidths={[160, 96, "auto"]}
                    >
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
        </Flex>
        <Flex justify="end" gap="2" mt="5">
          <button type="button" className="btn-sec" disabled={busy} onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn-primary"
            disabled={busy || !preview.files.length}
            onClick={onConfirm}
          >
            <Check size={14} />
            {busy ? "写入中…" : restoring ? "确认恢复" : "确认应用"}
          </button>
        </Flex>
      </Dialog.Content>
    </Dialog.Root>
  );
}
