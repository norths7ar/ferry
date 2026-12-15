import { formatNumber, formatTime } from "../../lib/format";
import { Table, Tooltip } from "@radix-ui/themes";
import type { components } from "../../api/schema";
import { DataTable, EmptyState } from "../../components/ui";
import { ProviderIcon } from "../../components/BrandIcons";

type Summary = components["schemas"]["RequestSummary"];
type Bucket = components["schemas"]["RequestBucket"];
type RequestRecord = components["schemas"]["RequestView"];
type Provider = components["schemas"]["ProviderView"];

const compactTokens = new Intl.NumberFormat("en-US", {
  notation: "compact",
  maximumFractionDigits: 2,
});

export function UsageSummary({ summary, trend }: { summary: Summary; trend: Bucket[] }) {
  const peak = Math.max(1, ...trend.map((bucket) => bucket.count));
  const metrics = [
    ["请求总数", summary.total_requests],
    ["失败请求", summary.error_count],
    ["输入 Token", summary.input_tokens],
    ["输出 Token", summary.output_tokens],
    ["推理 Token", summary.reasoning_tokens],
    ["缓存命中", summary.cached_input_tokens],
  ] as const;
  return (
    <div className="metrics-strip">
      {metrics.map(([label, value], index) => (
        <div key={label}>
          {label}
          <Tooltip content={formatNumber(value)}>
            <b tabIndex={0} className={label === "失败请求" && value ? "metric-error" : undefined}>
              {index >= 2 && value != null ? compactTokens.format(value) : formatNumber(value)}
            </b>
          </Tooltip>
        </div>
      ))}
      <div className="request-trend">
        请求趋势
        <div>
          {trend.map((bucket, index) => (
            <Tooltip
              key={index}
              content={formatTime(bucket.start) + " 起 · " + formatNumber(bucket.count) + " 次"}
            >
              <i
                style={{
                  height: Math.max(4, (100 * bucket.count) / peak) + "%",
                  opacity: bucket.count ? 1 : 0.15,
                }}
              />
            </Tooltip>
          ))}
        </div>
      </div>
    </div>
  );
}

const statusLabels: Record<string, string> = {
  completed: "成功",
  error: "失败",
  cancelled: "取消",
};

export function RequestTable({
  requests,
  providers,
}: {
  requests: RequestRecord[];
  providers: ReadonlyMap<string, Provider>;
}) {
  return (
    <div>
      <DataTable
        className="request-table"
        columnWidths={["13%", "16%", "14%", "7%", "8%", "14%", "14%", "14%"]}
        headers={["时间", "模型", "提供商", "状态", "耗时", "输入 / 输出", "推理 / 缓存", "错误码"]}
      >
        {requests.map((request) => {
          const provider = providers.get(request.provider_id);
          return (
            <Table.Row key={request.id}>
              <Table.Cell>{formatTime(request.started_at)}</Table.Cell>
              <Table.Cell>{request.model_id}</Table.Cell>
              <Table.Cell>
                {provider && <ProviderIcon kind={provider.kind} size={17} />}
                {provider?.name ?? request.provider_id}
              </Table.Cell>
              <Table.Cell>
                <span className="request-status" data-status={request.status}>
                  {statusLabels[request.status] ?? request.status}
                </span>
              </Table.Cell>
              <Table.Cell>{(request.duration_ms / 1000).toFixed(2)} s</Table.Cell>
              <Table.Cell>
                {formatNumber(request.input_tokens)} <span>/</span>{" "}
                {formatNumber(request.output_tokens)}
              </Table.Cell>
              <Table.Cell>
                {formatNumber(request.reasoning_tokens)} <span>/</span>{" "}
                {formatNumber(request.cached_input_tokens)}
              </Table.Cell>
              <Table.Cell className={request.error_code ? "request-error" : undefined}>
                {request.error_code || "—"}
              </Table.Cell>
            </Table.Row>
          );
        })}
      </DataTable>
      {!requests.length && <EmptyState title="暂无请求记录" />}
    </div>
  );
}
