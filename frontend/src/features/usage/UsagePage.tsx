import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Flex, Text } from "@radix-ui/themes";
import { ChevronLeft, ChevronRight, RotateCcw } from "lucide-react";
import { modelsQuery, providersQuery } from "../../api/queries";
import { requestsQuery, requestSummaryQuery, REQUEST_PAGE_SIZE } from "./queries";
import { ErrorNotice, Loading, WorkSurface } from "../../components/ui";
import { TimeRangeFilter, type TimeRange } from "./TimeRangeFilter";
import { FilterSelect } from "./FilterSelect";
import { Combobox } from "./Combobox";
import "./usage.css";
import { RequestTable, UsageSummary } from "./Observations";

function computePresetStart(range: TimeRange, anchorMs: number): string {
  if (range === "24h") return new Date(anchorMs - 24 * 3600 * 1000).toISOString();
  if (range === "7d") return new Date(anchorMs - 7 * 24 * 3600 * 1000).toISOString();
  if (range === "30d") return new Date(anchorMs - 30 * 24 * 3600 * 1000).toISOString();
  return "";
}

export function UsagePage() {
  const [range, setRange] = useState<TimeRange>("24h");
  const [anchorMs, setAnchorMs] = useState(() => Date.now());
  const [providerId, setProviderId] = useState("");
  const [status, setStatus] = useState("");
  const [modelFilter, setModelFilter] = useState("");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [offset, setOffset] = useState(0);

  const providers = useQuery(providersQuery);
  const models = useQuery(modelsQuery);

  const filters = useMemo(
    () => ({
      provider_id: providerId,
      model_id: modelFilter.trim(),
      status,
      start:
        range === "custom"
          ? customStart
            ? new Date(customStart).toISOString()
            : ""
          : computePresetStart(range, anchorMs),
      end: range === "custom" && customEnd ? new Date(customEnd).toISOString() : "",
    }),
    [providerId, modelFilter, status, range, customStart, customEnd, anchorMs],
  );

  const records = useQuery(requestsQuery(filters, offset));
  const summary = useQuery(requestSummaryQuery(filters));

  const uniqueModelIds = [...new Set((models.data ?? []).map((item) => item.native_model_id))];
  const hasFilters = !!(providerId || status || modelFilter.trim() || range !== "24h");

  return (
    <WorkSurface className="usage-workspace">
      <div className="usage-toolbar">
        <TimeRangeFilter
          value={range}
          start={customStart}
          end={customEnd}
          onPresetChange={(next) => {
            setRange(next);
            setAnchorMs(Date.now());
            setOffset(0);
          }}
          onCustomApply={(start, end) => {
            setCustomStart(start);
            setCustomEnd(end);
            setRange("custom");
            setOffset(0);
          }}
        />
        <div className="usage-filters">
          <FilterSelect
            value={providerId}
            label="提供商"
            className="usage-provider"
            onValueChange={(value) => {
              setProviderId(value);
              setOffset(0);
            }}
            options={[
              { value: "", label: "全部提供商" },
              ...(providers.data ?? []).map((provider) => ({
                value: provider.id,
                label: provider.name,
              })),
            ]}
          />
          <FilterSelect
            value={status}
            label="状态"
            className="usage-status"
            onValueChange={(value) => {
              setStatus(value);
              setOffset(0);
            }}
            options={[
              { value: "", label: "全部状态" },
              { value: "completed", label: "成功" },
              { value: "error", label: "仅错误" },
              { value: "cancelled", label: "已取消" },
            ]}
          />
          <div className="usage-model-filter">
            <Combobox
              value={modelFilter}
              onValueChange={(value) => {
                setModelFilter(value);
                setOffset(0);
              }}
              options={uniqueModelIds}
              label="模型筛选"
              placeholder="筛选模型 ID…"
            />
          </div>
          <button
            type="button"
            className="usage-reset"
            disabled={!hasFilters}
            onClick={() => {
              setRange("24h");
              setAnchorMs(Date.now());
              setProviderId("");
              setStatus("");
              setModelFilter("");
              setCustomStart("");
              setCustomEnd("");
              setOffset(0);
            }}
          >
            <RotateCcw size={13} />
            重置
          </button>
        </div>
      </div>

      <ErrorNotice error={records.error || summary.error || providers.error || models.error} />

      {summary.isPending ? <Loading /> : summary.data && <UsageSummary summary={summary.data} />}

      {records.isPending ? (
        <Loading />
      ) : (
        records.data && (
          <>
            <RequestTable
              requests={records.data.items}
              providers={
                new Map((providers.data || []).map((provider) => [provider.id, provider.name]))
              }
            />
            {records.data.total > 0 && (
              <Flex justify="between" align="center" gap="3" wrap="wrap">
                <Text color="gray" size="2">
                  共 {records.data.total} 条 · 第{" "}
                  {Math.floor(records.data.offset / records.data.limit) + 1} 页
                </Text>
                <Flex gap="2">
                  <button
                    type="button"
                    className="btn-sec sm"
                    disabled={records.isPlaceholderData || offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - REQUEST_PAGE_SIZE))}
                  >
                    <ChevronLeft size={14} />
                    上一页
                  </button>
                  <button
                    type="button"
                    className="btn-sec sm"
                    disabled={
                      records.isPlaceholderData || offset + REQUEST_PAGE_SIZE >= records.data.total
                    }
                    onClick={() => setOffset(offset + REQUEST_PAGE_SIZE)}
                  >
                    下一页
                    <ChevronRight size={14} />
                  </button>
                </Flex>
              </Flex>
            )}
          </>
        )
      )}
    </WorkSurface>
  );
}
