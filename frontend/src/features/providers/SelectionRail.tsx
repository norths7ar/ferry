import { useLayoutEffect, useRef, type ReactNode } from "react";

/** Follow the selected connection in both the vertical and wrapped layouts. */
export function SelectionRail({
  selectedKey,
  label,
  children,
}: {
  selectedKey: string;
  label: string;
  children: ReactNode;
}) {
  const track = useRef<HTMLDivElement>(null);
  const marker = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const container = track.current;
    const indicator = marker.current;
    if (!container || !indicator) return;
    const measure = () => {
      const selected = container.querySelector<HTMLElement>('[aria-selected="true"]');
      if (!selected) return;
      indicator.style.height = `${selected.offsetHeight}px`;
      indicator.style.width = `${selected.offsetWidth}px`;
      indicator.style.transform = `translate(${selected.offsetLeft}px, ${selected.offsetTop}px)`;
    };
    measure();
    const frame = requestAnimationFrame(() => container.classList.add("selection-rail-ready"));
    const observer = new ResizeObserver(measure);
    observer.observe(container);
    container.querySelectorAll('[role="option"]').forEach((option) => observer.observe(option));
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [selectedKey, children]);
  return (
    <div className="provider-list">
      <div
        ref={track}
        className="selection-rail"
        role="listbox"
        aria-label={label}
        onKeyDown={(event) => {
          if (
            !["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)
          )
            return;
          const options = Array.from(
            event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="option"]'),
          );
          const current = options.findIndex((option) => option === event.target);
          if (current < 0) return;
          event.preventDefault();
          const next =
            event.key === "Home"
              ? 0
              : event.key === "End"
                ? options.length - 1
                : Math.max(
                    0,
                    Math.min(
                      options.length - 1,
                      current + (event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : -1),
                    ),
                  );
          options[next]?.focus();
          options[next]?.click();
        }}
      >
        <div ref={marker} className="selection-rail-marker" aria-hidden="true" />
        {children}
      </div>
    </div>
  );
}
