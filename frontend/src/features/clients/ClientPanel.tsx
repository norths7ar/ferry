import { useRef } from "react";
import { Callout, Heading, Text } from "@radix-ui/themes";
import {
  AlertTriangle,
  Check,
  RefreshCw,
  ArrowRight,
  Laptop,
  Sailboat,
  Waypoints,
  RotateCcw,
} from "lucide-react";

import { ClientIcon } from "../../components/BrandIcons";
import { ErrorNotice } from "../../components/ui";
import { CodexModelSelect } from "./CodexModelSelect";
import { ConfigurationDirectory } from "./ConfigurationDirectory";
import { ConfigurationPreview } from "./ConfigurationPreview";
import type { ModelChoice } from "./available-models";
import { clientNames, type Client } from "./client-config";
import { useClientConfiguration, type ClientOperation } from "./useClientConfiguration";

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

export function ClientPanel({ client, models }: { client: Client; models: ModelChoice[] }) {
  const configuration = useClientConfiguration(client, models);
  const { status, busy, pendingPreview } = configuration;
  const checked = status.data;
  const name = clientNames[client];
  const section = useRef<HTMLElement>(null);
  const previewTrigger = useRef<HTMLButtonElement | null>(null);
  const applyButton = useRef<HTMLButtonElement>(null);
  const checkButton = useRef<HTMLButtonElement>(null);
  const stateLabel = status.isPending
    ? "检查中…"
    : status.isError
      ? "检查失败"
      : checked?.conflict
        ? "配置需处理"
        : checked?.configured
          ? "已配置"
          : "未配置";
  const stateTone =
    status.isError || checked?.conflict ? "bad" : checked?.configured ? "ok" : "idle";

  function preview(operation: ClientOperation, trigger: HTMLButtonElement) {
    previewTrigger.current = trigger;
    configuration.requestPreview(operation);
  }

  function returnPreviewFocus() {
    const trigger = previewTrigger.current;
    if (trigger?.isConnected && !trigger.disabled) trigger.focus();
    else if (applyButton.current && !applyButton.current.disabled) applyButton.current.focus();
    else if (checkButton.current && !checkButton.current.disabled) checkButton.current.focus();
    else section.current?.focus();
  }

  return (
    <section
      className="harness-client"
      data-client={client}
      aria-labelledby={`${client}-heading`}
      ref={section}
      tabIndex={-1}
    >
      <header className="harness-header">
        <svg
          className="harness-waves"
          viewBox="0 0 400 110"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {Array.from({ length: 16 }, (_, i) => (
            <path
              key={i}
              d={`M0 ${95 + i * 3} C176 ${94 + i * 4},200 ${-72 + i * 13},304 ${46 + i * 3} S415 ${-38 + i * 3},480 60`}
            />
          ))}
        </svg>
        <div className="harness-heading">
          <ClientIcon client={client} size={44} />
          <Heading id={`${client}-heading`} as="h2" size="5">
            {name}
          </Heading>
          <span className={`harness-state ${stateTone}`}>
            <span className={`status-dot ${stateTone}`} />
            {stateLabel}
          </span>
        </div>
        <button
          ref={checkButton}
          type="button"
          className="text-action muted"
          disabled={busy}
          aria-label={`检查 ${name} 配置`}
          onClick={configuration.refresh}
        >
          <RefreshCw size={13} className={status.isFetching ? "spin" : undefined} />
          检查
        </button>
      </header>

      {checked?.detail && (
        <Callout.Root color={checked.conflict ? "red" : "amber"} size="1">
          <Callout.Icon>
            <AlertTriangle size={15} />
          </Callout.Icon>
          <Callout.Text>
            {(checked.code && reasonLabels[checked.code]) || checked.detail}
          </Callout.Text>
        </Callout.Root>
      )}
      <ErrorNotice error={status.error} />

      <div className="harness-settings">
        <ConfigurationDirectory
          client={client}
          configPath={configuration.configPath}
          target={configuration.target}
          placeholder={checked?.target}
          disabled={busy}
          onSelect={configuration.selectTarget}
        />
        {client === "codex" ? (
          <>
            <div className="harness-setting">
              <span className="harness-setting-label">主模型</span>
              <CodexModelSelect
                label="Codex 主模型"
                value={configuration.model}
                models={models}
                disabled={busy}
                onChange={(model) => configuration.selectModel({ model })}
              />
            </div>
            <div className="harness-setting">
              <span className="harness-setting-label">默认子代理模型</span>
              <CodexModelSelect
                label="Codex 默认子代理模型"
                value={configuration.subagentModel}
                models={models}
                disabled={busy}
                optional
                onChange={(subagentModel) => configuration.selectModel({ subagentModel })}
              />
            </div>
            {!models.length && (
              <Text size="2" color="gray">
                暂无可用文本模型，请先在「提供商与模型」页添加模型。
              </Text>
            )}
          </>
        ) : (
          <div className="harness-setting harness-route">
            <span className="harness-setting-label">
              {checked?.configured ? "请求路径" : "接入后的请求路径"}
            </span>
            <div>
              <Laptop size={17} /> Harness
              <i />
              <Sailboat size={17} /> Ferry
              <i />
              <Waypoints size={17} />
              提供商
            </div>
          </div>
        )}
      </div>

      <ErrorNotice error={configuration.error} />
      <footer className="harness-actions">
        <span className="harness-feedback" role="status">
          {configuration.message && (
            <>
              <Check size={14} />
              {configuration.message}
            </>
          )}
        </span>
        <button
          ref={applyButton}
          type="button"
          className={checked?.configured ? "text-action" : "btn-primary"}
          disabled={busy || !checked || checked.conflict || (client === "codex" && !models.length)}
          onClick={(event) => preview("apply", event.currentTarget)}
        >
          {pendingPreview === "apply"
            ? "生成预览…"
            : checked?.configured
              ? "更新接入配置"
              : "预览接入"}
          <ArrowRight size={15} />
        </button>
        {checked?.managed && (
          <button
            type="button"
            className="text-action muted"
            disabled={busy || !checked.recoverable}
            onClick={(event) => preview("restore", event.currentTarget)}
          >
            <RotateCcw size={14} />
            {pendingPreview === "restore" ? "生成预览…" : "恢复原配置"}
          </button>
        )}
      </footer>

      {configuration.preview && (
        <ConfigurationPreview
          preview={configuration.preview}
          busy={configuration.committing}
          onConfirm={configuration.confirmPreview}
          onClose={configuration.closePreview}
          onReturnFocus={returnPreviewFocus}
        />
      )}
    </section>
  );
}
