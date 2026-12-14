import { useEffect, useRef, useState, type ReactNode } from "react";
import { AlertDialog, Badge, Box, Callout, Flex, Spinner, Table, Text } from "@radix-ui/themes";
import { AlertCircle, Inbox } from "lucide-react";
import { ApiError } from "../api/client";
import { fieldNames, modelIdLabel } from "../lib/model-fields";

export function WorkSurface({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`work-surface ${className}`}>{children}</div>;
}

export function Field({
  label,
  hint,
  children,
}: {
  label: ReactNode;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <Text as="label" size="2" weight="medium" className="field">
      <span>{label}</span>
      {children}
      {hint && (
        <Text size="1" color="gray" weight="regular">
          {hint}
        </Text>
      )}
    </Text>
  );
}

const metadataLabels: Record<string, string> = fieldNames;
const fieldLabels: Record<string, string> = {
  body: "表单",
  query: "筛选",
  name: "名称",
  base_url: "服务地址",
  protocol: "协议",
  api_key: "API Key",
  model: "主模型",
  model_id: "模型",
  provider_id: "提供商",
  route_id: "模型路由",
  target_dir: "目标目录",
  callback_url: "回调地址",
  start: "开始时间",
  end: "结束时间",
  metadata: "模型信息",
  options: "接入设置",
  roles: "角色",
  description: "说明",
  native_model_id: modelIdLabel,
};

export function ErrorNotice({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <Callout.Root color="red" role="alert" size="1">
      <Callout.Icon>
        <AlertCircle size={15} />
      </Callout.Icon>
      <Callout.Text>
        {error instanceof Error ? error.message : "操作失败，请重试。"}
        {error instanceof ApiError &&
          error.detail.fields?.map((field, index) => (
            <Text as="span" style={{ display: "block" }} size="1" key={index}>
              {field.loc
                .map((part, i, path) => {
                  if (typeof part === "number") return String(part + 1);
                  const labels = path[i - 1] === "metadata" ? metadataLabels : fieldLabels;
                  return labels[part] || "字段";
                })
                .join(" · ")}
              ：{field.message}
            </Text>
          ))}
      </Callout.Text>
    </Callout.Root>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <Flex className="empty-state" align="center" direction="column" gap="2">
      <Inbox size={24} strokeWidth={1.4} />
      <Text weight="medium" size="2">
        {title}
      </Text>
      {description && (
        <Text color="gray" size="2" align="center">
          {description}
        </Text>
      )}
      {action && <Box mt="2">{action}</Box>}
    </Flex>
  );
}

export function Loading() {
  return (
    <Flex role="status" align="center" gap="2" py="5">
      <Spinner />
      <Text color="gray" size="2">
        加载中…
      </Text>
    </Flex>
  );
}

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = "确认",
  onConfirm,
  pending,
  error,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  confirmLabel?: string;
  onConfirm: () => void;
  pending?: boolean;
  error?: unknown;
}) {
  return (
    <AlertDialog.Root open={open} onOpenChange={onOpenChange}>
      <AlertDialog.Content maxWidth="420px">
        <AlertDialog.Title>{title}</AlertDialog.Title>
        <AlertDialog.Description size="2" color="gray">
          {description}
        </AlertDialog.Description>
        {!!error && (
          <Box mt="3">
            <ErrorNotice error={error} />
          </Box>
        )}
        <Flex justify="end" gap="2" mt="5">
          <AlertDialog.Cancel>
            <button type="button" className="btn-sec" disabled={pending}>
              取消
            </button>
          </AlertDialog.Cancel>
          <button type="button" className="btn-primary" disabled={pending} onClick={onConfirm}>
            {pending ? "处理中…" : confirmLabel}
          </button>
        </Flex>
      </AlertDialog.Content>
    </AlertDialog.Root>
  );
}

export function DataTable({
  headers,
  children,
  className = "",
  columnWidths,
}: {
  headers: string[];
  children: ReactNode;
  className?: string;
  columnWidths?: (number | string)[];
}) {
  return (
    <Box className={`table-scroll ${className}`}>
      <Table.Root variant="ghost">
        {columnWidths && (
          <colgroup>
            {columnWidths.map((width, index) => (
              <col key={index} style={{ width }} />
            ))}
          </colgroup>
        )}
        <Table.Header>
          <Table.Row>
            {headers.map((header) => (
              <Table.ColumnHeaderCell key={header}>{header}</Table.ColumnHeaderCell>
            ))}
          </Table.Row>
        </Table.Header>
        <Table.Body>{children}</Table.Body>
      </Table.Root>
    </Box>
  );
}

export function CopyablePill({ value }: { value: string }) {
  const [copyResult, setCopyResult] = useState<"copied" | "failed" | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, []);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopyResult("copied");
    } catch {
      setCopyResult("failed");
    }
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      setCopyResult(null);
      timerRef.current = null;
    }, 1300);
  }

  return (
    <span className="copy-pill-wrap">
      <button
        type="button"
        className="copy-pill"
        title={`${value}（点击复制）`}
        onClick={handleCopy}
      >
        {value}
      </button>
      {copyResult && (
        <span className="copy-bubble" role="status" aria-live="polite">
          <span className={`status-dot ${copyResult === "copied" ? "ok" : "bad"}`} />
          {copyResult === "copied" ? "已复制" : "复制失败"}
        </span>
      )}
    </span>
  );
}

export function StatusBadge({
  tone,
  children,
}: {
  tone: "good" | "warn" | "bad" | "neutral";
  children: ReactNode;
}) {
  const colors = { good: "green", warn: "amber", bad: "red", neutral: "gray" } as const;
  return (
    <Badge color={colors[tone]} variant="soft" radius="full">
      {children}
    </Badge>
  );
}
