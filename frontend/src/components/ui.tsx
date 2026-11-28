import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  AlertDialog,
  Badge,
  Box,
  Callout,
  Flex,
  Heading,
  Spinner,
  Table,
  Text,
} from "@radix-ui/themes";
import { AlertCircle, ChevronRight, Inbox } from "lucide-react";
import { ApiError } from "../api/client";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <Flex justify="between" align="center" gap="4" wrap="wrap">
      <Box>
        <Heading as="h1" size="5" weight="bold">
          {title}
        </Heading>
        {description && (
          <Text as="p" color="gray" mt="1" size="2">
            {description}
          </Text>
        )}
      </Box>
      {actions}
    </Flex>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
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

export function Disclosure({
  label,
  defaultOpen = false,
  children,
}: {
  label: string;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <Box>
      <button
        type="button"
        className="disclosure-trigger"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <ChevronRight size={15} className={`disclosure-chevron${open ? " open" : ""}`} />
        {label}
      </button>
      {open && <div className="disclosure-body">{children}</div>}
    </Box>
  );
}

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
  context_length: "上下文长度",
  start: "开始时间",
  end: "结束时间",
  metadata: "模型信息",
  options: "接入设置",
  roles: "角色",
  description: "说明",
  native_model_id: "模型 ID",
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
                .map((part) =>
                  typeof part === "number" ? String(part + 1) : fieldLabels[part] || "字段",
                )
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

export function DataTable({ headers, children }: { headers: string[]; children: ReactNode }) {
  return (
    <Box className="table-scroll">
      <Table.Root variant="ghost">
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
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, []);

  function handleCopy() {
    void navigator.clipboard?.writeText(value);
    setCopied(true);
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      setCopied(false);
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
      {copied && (
        <span className="copy-bubble" role="status" aria-live="polite">
          <span className="status-dot ok" />
          已复制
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

export function formatNumber(value: number | null | undefined): string {
  return value == null ? "—" : new Intl.NumberFormat("zh-CN").format(value);
}

export function formatContext(tokens: number | null | undefined): string {
  if (tokens == null) return "—";
  if (tokens >= 1_000_000) return `${+(tokens / 1_000_000).toFixed(1)}M`;
  if (tokens >= 1_000) return `${Math.round(tokens / 1_000)}K`;
  return String(tokens);
}

export function formatTime(value: string): string {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(value));
}
