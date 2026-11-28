import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

export type AppearanceMode = "light" | "dark";

type ThemeState = {
  mode: AppearanceMode;
  setMode: (mode: AppearanceMode) => void;
};

const STORAGE_KEY = "ferry.appearance.v2";
const ThemeContext = createContext<ThemeState | null>(null);

function readStoredMode(): AppearanceMode {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw === "dark" || raw === "light") return raw;
  } catch {
    // Ignore storage access errors.
  }
  return "light";
}

export function ThemeModeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<AppearanceMode>(readStoredMode);

  useEffect(() => {
    document.documentElement.style.colorScheme = mode;
    document.documentElement.dataset.theme = mode;
  }, [mode]);

  const setMode = (next: AppearanceMode) => {
    setModeState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage access errors.
    }
  };

  const value = useMemo(() => ({ mode, setMode }), [mode]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useThemeMode(): ThemeState {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("ThemeModeProvider is required.");
  return value;
}
