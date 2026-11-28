import { useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Flex, SegmentedControl, Select, Text, TextField } from "@radix-ui/themes";
import { ChevronLeft, ChevronRight, RotateCcw, Search } from "lucide-react";
import { api, queryString } from "../api/client";
import type { components } from "../api/schema";
import { ErrorNotice, Loading } from "../components/ui";
import { RequestTable, UsageSummary } from "../components/Observations";

type TimeRange = "24h" | "7d" | "30d" | "all" | "custom";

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

  const providers = useQuery({
    queryKey: ["providers"],
    queryFn: ({ signal }) =>
      api<components["schemas"]["ProviderView"][]>("/api/providers", { signal }),
  });

  const models = useQuery({
    queryKey: ["models"],
    queryFn: ({ signal }) => api<components["schemas"]["ModelView"][]>("/api/models", { signal }),
  });

  const rangeInvalid =
    range === "custom" &&
    !!customStart &&
    !!customEnd &&
    new Date(customStart) >= new Date(customEnd);

  const filters = useMemo(
    () => ({
      provider_id: providerId,
      model_id: modelFilter.trim(),
      status,
      start:
        range === "custom"
          ? customStart && !rangeInvalid
            ? new Date(customStart).toISOString()
            : ""
          : computePresetStart(range, anchorMs),
      end:
        range === "custom" && customEnd && !rangeInvalid ? new Date(customEnd).toISOString() : "",
    }),
    [providerId, modelFilter, status, range, customStart, customEnd, rangeInvalid, anchorMs],
  );

  const records = useQuery({
    queryKey: ["requests", filters, offset],
    queryFn: ({ signal }) =>
      api<components["schemas"]["RequestPage"]>(
        `/api/requests${queryString({ ...filters, limit: 25, offset })}`,
        { signal },
      ),
    enabled: !rangeInvalid,
    placeholderData: keepPreviousData,
  });

  const summary = useQuery({
    queryKey: ["request-summary", filters],
    queryFn: ({ signal }) =>
      api<components["schemas"]["RequestSummary"]>(`/api/requests/summary${queryString(filters)}`, {
        signal,
      }),
    enabled: !rangeInvalid,
    placeholderData: keepPreviousData,
  });

  const uniqueModelIds = [...new Set((models.data ?? []).map((item) => item.native_model_id))];
  const hasFilters = !!(providerId || status || modelFilter.trim() || range !== "24h");

  return (
    <Flex direction="column" gap="5">
      <Flex direction="column" gap="3">
        <Flex gap="2" align="center" justify="between" wrap="wrap">
          <Flex gap="2" align="center" wrap="wrap">
            <Select.Root
              value={providerId || "all"}
              onValueChange={(value) => {
                setProviderId(value === "all" ? "" : value);
                setOffset(0);
              }}
            >
              <Select.Trigger aria-label="提供商" />
              <Select.Content position="popper">
                <Select.Item value="all">全部提供商</Select.Item>
                {providers.data?.map((provider) => (
                  <Select.Item key={provider.id} value={provider.id}>
                    {provider.name}
                  </Select.Item>
                ))}
              </Select.Content>
            </Select.Root>

            <Select.Root
              value={status || "all"}
              onValueChange={(value) => {
                setStatus(value === "all" ? "" : value);
                setOffset(0);
              }}
            >
              <Select.Trigger aria-label="状态" />
              <Select.Content position="popper">
                <Select.Item value="all">全部状态</Select.Item>
                <Select.Item value="completed">成功</Select.Item>
                <Select.Item value="error">仅错误</Select.Item>
                <Select.Item value="cancelled">已取消</Select.Item>
              </Select.Content>
            </Select.Root>

            <div style={{ width: 210 }}>
              <TextField.Root
                value={modelFilter}
                onChange={(event) => {
                  setModelFilter(event.target.value);
                  setOffset(0);
                }}
                placeholder="筛选模型 ID…"
                list="ferry-model-ids"
                aria-label="模型筛选"
              >
                <TextField.Slot>
                  <Search size={14} />
                </TextField.Slot>
              </TextField.Root>
              <datalist id="ferry-model-ids">
                {uniqueModelIds.map((id) => (
                  <option key={id} value={id} />
                ))}
              </datalist>
            </div>

            {hasFilters && (
              <button
                type="button"
                className="btn-sec sm"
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
            )}
          </Flex>

          <SegmentedControl.Root
            size="2"
            value={range}
            onValueChange={(value) => {
              setRange(value as TimeRange);
              setAnchorMs(Date.now());
              setOffset(0);
            }}
          >
            <SegmentedControl.Item value="24h">24 小时</SegmentedControl.Item>
            <SegmentedControl.Item value="7d">7 天</SegmentedControl.Item>
            <SegmentedControl.Item value="30d">30 天</SegmentedControl.Item>
            <SegmentedControl.Item value="all">全部</SegmentedControl.Item>
            <SegmentedControl.Item value="custom">自定义</SegmentedControl.Item>
          </SegmentedControl.Root>
        </Flex>

        {range === "custom" && (
          <Flex gap="2" align="center" wrap="wrap">
            <Text size="2" color="gray">
              时间范围
            </Text>
            <TextField.Root
              type="datetime-local"
              value={customStart}
              onChange={(event) => {
                setCustomStart(event.target.value);
                setOffset(0);
              }}
              aria-label="开始时间"
            />
            <Text size="2" color="gray">
              至
            </Text>
            <TextField.Root
              type="datetime-local"
              value={customEnd}
              onChange={(event) => {
                setCustomEnd(event.target.value);
                setOffset(0);
              }}
              aria-label="结束时间"
            />
          </Flex>
        )}
      </Flex>

      <ErrorNotice
        error={
          (rangeInvalid ? new Error("开始时间必须早于结束时间。") : null) ||
          records.error ||
          summary.error ||
          providers.error
        }
      />

      {!rangeInvalid &&
        (summary.isPending ? <Loading /> : summary.data && <UsageSummary summary={summary.data} />)}

      {!rangeInvalid &&
        (records.isPending ? (
          <Loading />
        ) : (
          records.data && (
            <>
              <RequestTable
                requests={records.data.items}
                providers={Object.fromEntries(
                  (providers.data || []).map((provider) => [provider.id, provider.name]),
                )}
              />
              {records.data.total > 0 && (
                <Flex justify="between" align="center" gap="3" wrap="wrap">
                  <Text color="gray" size="2">
                    共 {records.data.total} 条 · 第 {Math.floor(offset / 25) + 1} 页
                  </Text>
                  <Flex gap="2">
                    <button
                      type="button"
                      className="btn-sec sm"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - 25))}
                    >
                      <ChevronLeft size={14} />
                      上一页
                    </button>
                    <button
                      type="button"
                      className="btn-sec sm"
                      disabled={offset + 25 >= records.data.total}
                      onClick={() => setOffset(offset + 25)}
                    >
                      下一页
                      <ChevronRight size={14} />
                    </button>
                  </Flex>
                </Flex>
              )}
            </>
          )
        ))}
    </Flex>
  );
}
