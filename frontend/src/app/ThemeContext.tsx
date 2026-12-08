import {
  createContext,
  useCallback,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import type { ReactNode } from "react";

type ResolvedMode = "light" | "dark";
export type AppearanceMode = ResolvedMode | "system";

type ThemeState = {
  mode: AppearanceMode;
  resolvedMode: ResolvedMode;
  setMode: (mode: AppearanceMode) => void;
};

const STORAGE_KEY = "ferry.appearance.v2";
const systemDarkMode = window.matchMedia("(prefers-color-scheme: dark)");
const ThemeContext = createContext<ThemeState | null>(null);

function subscribeToSystemMode(onChange: () => void) {
  systemDarkMode.addEventListener("change", onChange);
  return () => systemDarkMode.removeEventListener("change", onChange);
}

function readSystemMode(): ResolvedMode {
  return systemDarkMode.matches ? "dark" : "light";
}

function readStoredMode(): AppearanceMode {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw === "dark" || raw === "light" || raw === "system") return raw;
  } catch {
    // Ignore storage access errors.
  }
  return "light";
}

export function ThemeModeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<AppearanceMode>(readStoredMode);
  const systemMode = useSyncExternalStore(subscribeToSystemMode, readSystemMode);
  const resolvedMode = mode === "system" ? systemMode : mode;
  const previousMode = useRef(resolvedMode);

  useLayoutEffect(() => {
    const root = document.documentElement;
    const changed = previousMode.current !== resolvedMode;
    previousMode.current = resolvedMode;
    if (changed) root.classList.add("theme-transitioning");
    root.style.colorScheme = resolvedMode;
    root.dataset.theme = resolvedMode;
    const timer = changed
      ? window.setTimeout(() => root.classList.remove("theme-transitioning"), 260)
      : undefined;
    return () => {
      if (timer !== undefined) window.clearTimeout(timer);
      root.classList.remove("theme-transitioning");
    };
  }, [resolvedMode]);

  const setMode = useCallback((next: AppearanceMode) => {
    setModeState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage access errors.
    }
  }, []);

  const value = useMemo(() => ({ mode, resolvedMode, setMode }), [mode, resolvedMode, setMode]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useThemeMode(): ThemeState {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("ThemeModeProvider is required.");
  return value;
}
