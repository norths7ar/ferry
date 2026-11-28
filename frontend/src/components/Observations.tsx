import { Table, Text } from "@radix-ui/themes";
import type { components } from "../api/schema";
import { DataTable, EmptyState, formatNumber, formatTime, StatusBadge } from "./ui";

type Summary = components["schemas"]["RequestSummary"];
type RequestRecord = components["schemas"]["RequestView"];

export function UsageSummary({ summary }: { summary: Summary }) {
  const metrics = [
    ["请求总数", summary.total_requests],
    ["错误", summary.error_count],
    ["输入 Token", summary.input_tokens],
    ["输出 Token", summary.output_tokens],
    ["推理 Token", summary.reasoning_tokens],
    ["缓存命中", summary.cached_input_tokens],
  ] as const;
  return (
    <div className="metrics-strip">
      {metrics.map(([label, value]) => (
        <div className="metric-cell" key={label}>
          <Text color="gray" size="1" as="div">
            {label}
          </Text>
          <Text size="5" weight="bold" as="div" mt="1" className="mono">
            {formatNumber(value)}
          </Text>
        </div>
      ))}
    </div>
  );
}

export function RequestTable({
  requests,
  providers,
}: {
  requests: RequestRecord[];
  providers: Record<string, string>;
}) {
  if (!requests.length) {
    return <EmptyState title="暂无请求记录" description="通过 Ferry 发起调用后会在这里显示。" />;
  }
  return (
    <DataTable
      headers={["时间", "提供商 / 模型", "状态", "耗时", "输入 / 输出", "推理 / 缓存", "错误码"]}
    >
      {requests.map((request) => (
        <Table.Row key={request.id}>
          <Table.Cell className="nowrap">
            <Text size="2" color="gray">
              {formatTime(request.started_at)}
            </Text>
          </Table.Cell>
          <Table.Cell>
            <Text as="div" size="2" weight="medium">
              {providers[request.provider_id] || request.provider_id}
            </Text>
            <Text size="1" color="gray" className="mono">
              {request.model_id}
            </Text>
          </Table.Cell>
          <Table.Cell>
            <StatusBadge
              tone={
                request.status === "completed"
                  ? "good"
                  : request.status === "error"
                    ? "bad"
                    : "neutral"
              }
            >
              {({ completed: "成功", error: "失败", cancelled: "取消" } as Record<string, string>)[
                request.status
              ] || request.status}
            </StatusBadge>
          </Table.Cell>
          <Table.Cell className="nowrap">
            <Text size="2" className="mono">
              {(request.duration_ms / 1000).toFixed(2)}s
            </Text>
          </Table.Cell>
          <Table.Cell className="nowrap">
            <Text size="2" className="mono">
              {formatNumber(request.input_tokens)} / {formatNumber(request.output_tokens)}
            </Text>
          </Table.Cell>
          <Table.Cell className="nowrap">
            <Text size="2" color="gray" className="mono">
              {formatNumber(request.reasoning_tokens)} / {formatNumber(request.cached_input_tokens)}
            </Text>
          </Table.Cell>
          <Table.Cell>
            <Text color={request.error_code ? "red" : "gray"} size="1" className="mono">
              {request.error_code || "—"}
            </Text>
          </Table.Cell>
        </Table.Row>
      ))}
    </DataTable>
  );
}
