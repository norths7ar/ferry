import { useState } from "react";
import { Popover, TextField } from "@radix-ui/themes";
import { CalendarDays } from "lucide-react";
import { CalendarPanel } from "./CalendarPanel";
import "./time-range-filter.css";

export type TimeRange = "1h" | "24h" | "7d" | "30d" | "all" | "custom";
type Endpoint = "start" | "end";
type Draft = { date: string; time: string };
const presets = [
  ["1h", "1 小时"],
  ["24h", "24 小时"],
  ["7d", "7 天"],
  ["30d", "30 天"],
  ["all", "全部"],
] as const;
function split(value: string): Draft {
  const [date = "", time = ""] = value.split("T");
  return { date, time: time.slice(0, 5) };
}
function parse(draft: Draft): string | null {
  if (!draft.date && !draft.time) return "";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.date) || !/^\d{2}:\d{2}$/.test(draft.time)) return null;
  const [year, month, day] = draft.date.split("-").map(Number);
  const [hour, minute] = draft.time.split(":").map(Number);
  const value = `${draft.date}T${draft.time}`;
  const date = new Date(value);
  return date.getFullYear() === year &&
    date.getMonth() === month - 1 &&
    date.getDate() === day &&
    date.getHours() === hour &&
    date.getMinutes() === minute
    ? value
    : null;
}

export function TimeRangeFilter({
  value,
  start,
  end,
  onPresetChange,
  onCustomApply,
}: {
  value: TimeRange;
  start: string;
  end: string;
  onPresetChange: (value: Exclude<TimeRange, "custom">) => void;
  onCustomApply: (start: string, end: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [drafts, setDrafts] = useState<Record<Endpoint, Draft>>({
    start: split(start),
    end: split(end),
  });
  const [target, setTarget] = useState<Endpoint>("start");
  const [month, setMonth] = useState(
    () => new Date(new Date().getFullYear(), new Date().getMonth(), 1),
  );
  const [error, setError] = useState("");
  function edit(endpoint: Endpoint, patch: Partial<Draft>) {
    setDrafts((current) => ({ ...current, [endpoint]: { ...current[endpoint], ...patch } }));
    setError("");
  }
  function focusEndpoint(endpoint: Endpoint) {
    setTarget(endpoint);
    const date = new Date(`${drafts[endpoint].date}T00:00`);
    if (!Number.isNaN(date.getTime())) setMonth(new Date(date.getFullYear(), date.getMonth(), 1));
  }
  function changeOpen(next: boolean) {
    if (next) {
      setDrafts({ start: split(start), end: split(end) });
      setTarget("start");
      setError("");
      const date = start ? new Date(start) : new Date();
      setMonth(new Date(date.getFullYear(), date.getMonth(), 1));
    }
    setOpen(next);
  }

  return (
    <div className="time-range-filter" role="group" aria-label="时间范围">
      {presets.map(([range, label]) => (
        <button
          key={range}
          type="button"
          className="time-range-choice"
          aria-pressed={value === range}
          onClick={() => {
            setOpen(false);
            onPresetChange(range);
          }}
        >
          {label}
        </button>
      ))}
      <Popover.Root open={open} onOpenChange={changeOpen} modal={false}>
        <Popover.Trigger>
          <button
            type="button"
            className="time-range-choice"
            aria-pressed={value === "custom"}
            title={
              value === "custom"
                ? `${start.replace("T", " ") || "不限"} — ${end.replace("T", " ") || "不限"}`
                : undefined
            }
          >
            <CalendarDays size={15} />
            自定义
          </button>
        </Popover.Trigger>
        <Popover.Content
          className="time-range-popup"
          align="start"
          sideOffset={10}
          collisionPadding={12}
          aria-label="自定义时间范围"
        >
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const nextStart = parse(drafts.start),
                nextEnd = parse(drafts.end);
              if (nextStart === null || nextEnd === null) {
                setError("请输入有效的日期 YYYY-MM-DD 和时间 HH:mm，或清空该边界。");
                return;
              }
              if (nextStart && nextEnd && new Date(nextStart) >= new Date(nextEnd)) {
                setError("开始时间必须早于结束时间。");
                return;
              }
              onCustomApply(nextStart, nextEnd);
              setOpen(false);
            }}
          >
            <div className="time-range-endpoints">
              {(["start", "end"] as const).map((endpoint) => (
                <div
                  className="time-range-endpoint"
                  key={endpoint}
                  data-active={target === endpoint || undefined}
                >
                  <span className="time-range-label">{endpoint === "start" ? "开始" : "结束"}</span>
                  <TextField.Root
                    aria-label={`${endpoint === "start" ? "开始" : "结束"}日期`}
                    placeholder="YYYY-MM-DD"
                    value={drafts[endpoint].date}
                    maxLength={10}
                    onFocus={() => focusEndpoint(endpoint)}
                    onChange={(event) =>
                      edit(endpoint, {
                        date: event.target.value,
                        time: drafts[endpoint].time || "00:00",
                      })
                    }
                  >
                    <TextField.Slot side="right">
                      <button
                        type="button"
                        className="time-range-calendar-toggle"
                        aria-label={`选择${endpoint === "start" ? "开始" : "结束"}日期`}
                        onClick={() => focusEndpoint(endpoint)}
                      >
                        <CalendarDays size={14} />
                      </button>
                    </TextField.Slot>
                  </TextField.Root>
                  <TextField.Root
                    aria-label={`${endpoint === "start" ? "开始" : "结束"}时间`}
                    placeholder="HH:mm"
                    value={drafts[endpoint].time}
                    maxLength={5}
                    onFocus={() => setTarget(endpoint)}
                    onChange={(event) => edit(endpoint, { time: event.target.value })}
                  />
                  <button
                    type="button"
                    className="time-range-clear"
                    aria-label={`清空${endpoint === "start" ? "开始" : "结束"}时间`}
                    onClick={() => edit(endpoint, { date: "", time: "" })}
                  >
                    清空
                  </button>
                </div>
              ))}
            </div>
            <CalendarPanel
              month={month}
              onMonthChange={setMonth}
              selected={drafts[target].date}
              label={target === "start" ? "选择开始日期" : "选择结束日期"}
              onSelect={(date) => edit(target, { date, time: drafts[target].time || "00:00" })}
            />
            {error && (
              <p className="time-range-error" role="alert">
                {error}
              </p>
            )}
            <div className="time-range-actions">
              <Popover.Close>
                <button type="button" className="btn-sec">
                  取消
                </button>
              </Popover.Close>
              <button type="submit" className="btn-primary">
                应用
              </button>
            </div>
          </form>
        </Popover.Content>
      </Popover.Root>
      <i
        className="time-range-indicator"
        aria-hidden="true"
        style={{
          transform: `translateX(${(value === "custom" ? presets.length : presets.findIndex(([key]) => key === value)) * 100}%)`,
        }}
      />
    </div>
  );
}
