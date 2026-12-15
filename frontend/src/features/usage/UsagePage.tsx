import { useEffect, useMemo, useState } from "react";
import { focusManager, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, RotateCcw } from "lucide-react";
import { modelsQuery, providersQuery } from "../../api/queries";
import {
  requestsQuery,
  requestSummaryQuery,
  requestTrendQuery,
  REQUEST_PAGE_SIZE,
} from "./queries";
import { ErrorNotice, Loading, WorkSurface } from "../../components/ui";
import { TimeRangeFilter, type TimeRange } from "./TimeRangeFilter";
import { FilterSelect } from "./FilterSelect";
import { Combobox } from "./Combobox";
import "./usage.css";
import { RequestTable, UsageSummary } from "./Observations";

function computePresetStart(range: TimeRange, anchorMs: number): string {
  if (range === "1h") return new Date(anchorMs - 3600 * 1000).toISOString();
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

  function restart() {
    setAnchorMs(Date.now());
    setOffset(0);
  }

  // Advance relative windows together, keeping the same bounds across pages.
  useEffect(
    () =>
      focusManager.subscribe((focused) => {
        if (focused && range !== "custom") setAnchorMs(Date.now());
      }),
    [range],
  );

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
      end:
        range === "custom"
          ? customEnd
            ? new Date(customEnd).toISOString()
            : ""
          : new Date(anchorMs).toISOString(),
    }),
    [providerId, modelFilter, status, range, customStart, customEnd, anchorMs],
  );

  const records = useQuery(requestsQuery(filters, offset));
  const summary = useQuery(requestSummaryQuery(filters));
  const trend = useQuery(requestTrendQuery(filters));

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
            restart();
          }}
          onCustomApply={(start, end) => {
            setCustomStart(start);
            setCustomEnd(end);
            setRange("custom");
            restart();
          }}
        />
        <div className="usage-filters">
          <FilterSelect
            value={providerId}
            label="提供商"
            className="usage-provider"
            onValueChange={(value) => {
              setProviderId(value);
              restart();
            }}
            options={[
              { value: "", label: "全部提供商" },
              ...(providers.data ?? []).map((provider) => ({
                value: provider.id,
                label: provider.name,
                kind: provider.kind,
              })),
            ]}
          />
          <FilterSelect
            value={status}
            label="状态"
            className="usage-status"
            onValueChange={(value) => {
              setStatus(value);
              restart();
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
                restart();
              }}
              options={uniqueModelIds}
              label="模型筛选"
              placeholder="筛选模型 ID…"
            />
          </div>
          <button
            type="button"
            className="btn-sec"
            title="重置筛选"
            aria-label="重置筛选"
            disabled={!hasFilters}
            onClick={() => {
              setRange("24h");
              setProviderId("");
              setStatus("");
              setModelFilter("");
              setCustomStart("");
              setCustomEnd("");
              restart();
            }}
          >
            <RotateCcw size={16} />
          </button>
        </div>
      </div>

      {range === "custom" && (
        <div className="usage-period">
          {customStart.replace("T", " ") || "不限"} 至 {customEnd.replace("T", " ") || "不限"}
        </div>
      )}
      <ErrorNotice
        error={records.error || summary.error || trend.error || providers.error || models.error}
      />

      {summary.isPending || trend.isPending ? (
        <Loading />
      ) : (
        summary.data && <UsageSummary summary={summary.data} trend={trend.data ?? []} />
      )}

      {records.isPending ? (
        <Loading />
      ) : (
        records.data && (
          <>
            <RequestTable
              requests={records.data.items}
              providers={new Map((providers.data || []).map((provider) => [provider.id, provider]))}
            />
            {records.data.total > 0 && (
              <footer className="usage-pages">
                共 {records.data.total} 条
                <button
                  type="button"
                  className="btn-sec"
                  aria-label="上一页"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - REQUEST_PAGE_SIZE))}
                >
                  <ChevronLeft size={16} />
                </button>
                {Math.floor(records.data.offset / records.data.limit) + 1} /{" "}
                {Math.ceil(records.data.total / records.data.limit)}
                <button
                  type="button"
                  className="btn-sec"
                  aria-label="下一页"
                  disabled={offset + REQUEST_PAGE_SIZE >= records.data.total}
                  onClick={() => setOffset(offset + REQUEST_PAGE_SIZE)}
                >
                  <ChevronRight size={16} />
                </button>
              </footer>
            )}
          </>
        )
      )}
    </WorkSurface>
  );
}
