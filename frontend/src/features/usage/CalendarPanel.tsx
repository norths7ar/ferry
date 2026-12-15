import { useEffect, useRef } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

const weekdays = ["一", "二", "三", "四", "五", "六", "日"];
const pad = (n: number) => String(n).padStart(2, "0");
function dateText(date: Date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function CalendarPanel({
  month,
  onMonthChange,
  selected,
  label,
  onSelect,
}: {
  month: Date;
  onMonthChange: (month: Date) => void;
  selected: string;
  label: string;
  onSelect: (date: string) => void;
}) {
  const gridRef = useRef<HTMLDivElement>(null);
  const pendingFocus = useRef<string | null>(null);
  useEffect(() => {
    if (pendingFocus.current) {
      gridRef.current
        ?.querySelector<HTMLButtonElement>(`[data-date="${pendingFocus.current}"]`)
        ?.focus();
      pendingFocus.current = null;
    }
  }, [month]);
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const startDay = new Date(first);
  startDay.setDate(1 - ((first.getDay() + 6) % 7));
  const days = Array.from({ length: 42 }, (_, index) => {
    const day = new Date(startDay);
    day.setDate(day.getDate() + index);
    return day;
  });

  const today = dateText(new Date());
  const focusDay = days.some((day) => dateText(day) === selected)
    ? selected
    : days.some((day) => dateText(day) === today)
      ? today
      : dateText(first);

  return (
    <div className="time-range-calendar">
      <div className="time-range-month">
        <button
          type="button"
          aria-label="上个月"
          onClick={() => onMonthChange(new Date(month.getFullYear(), month.getMonth() - 1, 1))}
        >
          <ChevronLeft size={16} />
        </button>
        <span aria-live="polite">
          {month.getFullYear()} 年 {month.getMonth() + 1} 月
        </span>
        <button
          type="button"
          aria-label="下个月"
          onClick={() => onMonthChange(new Date(month.getFullYear(), month.getMonth() + 1, 1))}
        >
          <ChevronRight size={16} />
        </button>
      </div>
      <div className="time-range-weekdays" aria-hidden="true">
        {weekdays.map((day) => (
          <span key={day}>{day}</span>
        ))}
      </div>
      <div className="time-range-days" ref={gridRef} role="group" aria-label={label}>
        {days.map((day) => {
          const text = dateText(day);
          return (
            <button
              key={text}
              type="button"
              aria-label={text}
              aria-pressed={selected === text}
              aria-current={today === text ? "date" : undefined}
              tabIndex={text === focusDay ? 0 : -1}
              data-outside={day.getMonth() !== month.getMonth() || undefined}
              data-date={text}
              onClick={() => onSelect(text)}
              onKeyDown={(event) => {
                const delta = (
                  { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 } as Record<
                    string,
                    number
                  >
                )[event.key];
                if (
                  delta !== undefined ||
                  ["Home", "End", "PageUp", "PageDown"].includes(event.key)
                ) {
                  event.preventDefault();
                  const next = new Date(day);
                  if (event.key === "PageUp" || event.key === "PageDown") {
                    next.setDate(1);
                    next.setMonth(next.getMonth() + (event.key === "PageUp" ? -1 : 1));
                    next.setDate(
                      Math.min(
                        day.getDate(),
                        new Date(next.getFullYear(), next.getMonth() + 1, 0).getDate(),
                      ),
                    );
                  } else {
                    next.setDate(
                      next.getDate() +
                        (delta ??
                          (event.key === "Home"
                            ? -((day.getDay() + 6) % 7)
                            : 6 - ((day.getDay() + 6) % 7))),
                    );
                  }
                  const nextText = dateText(next);
                  const button = gridRef.current?.querySelector<HTMLButtonElement>(
                    `[data-date="${nextText}"]`,
                  );
                  if (
                    button &&
                    next.getMonth() === month.getMonth() &&
                    next.getFullYear() === month.getFullYear()
                  ) {
                    button.focus();
                  } else {
                    pendingFocus.current = nextText;
                    onMonthChange(new Date(next.getFullYear(), next.getMonth(), 1));
                  }
                }
              }}
            >
              {day.getDate()}
            </button>
          );
        })}
      </div>
    </div>
  );
}
