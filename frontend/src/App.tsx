import { NavLink, Route, Routes, Link, Navigate, useLocation } from "react-router";
import { lazy, Suspense, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { IconButton, Tooltip } from "@radix-ui/themes";
import { Activity, Cable, Layers3, Moon, Sailboat, Sun } from "lucide-react";
import { ProvidersPage } from "./pages/Providers";
import { EmptyState, Loading } from "./components/ui";
import { useThemeMode } from "./components/ThemeContext";

const HarnessPage = lazy(() =>
  import("./pages/Harness").then((module) => ({ default: module.HarnessPage })),
);
const UsagePage = lazy(() =>
  import("./pages/Usage").then((module) => ({ default: module.UsagePage })),
);

const navigation = [
  { to: "/", label: "提供商与模型", icon: Layers3 },
  { to: "/clients", label: "客户端接入", icon: Cable },
  { to: "/usage", label: "用量与错误", icon: Activity },
];

type HealthSnapshot = {
  ok: boolean;
  port?: number;
  detail?: string;
};

async function fetchHealth(signal: AbortSignal): Promise<HealthSnapshot> {
  const response = await fetch("/health", {
    signal,
    cache: "no-store",
    credentials: "same-origin",
  });
  const data = (await response.json().catch(() => null)) as HealthSnapshot | null;
  if (data && typeof data.ok === "boolean") return data;
  return { ok: response.ok };
}

export function App() {
  const { pathname } = useLocation();
  const { mode, setMode } = useThemeMode();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 15000,
    retry: false,
  });

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  const dotClass = health.isError
    ? "bad"
    : health.data?.ok
      ? "ok"
      : health.isPending
        ? "idle"
        : "warn";
  const host = typeof window !== "undefined" ? window.location.hostname : "127.0.0.1";
  const healthLabel = health.isError
    ? "服务未连接"
    : health.data?.ok
      ? `${host}:${health.data.port ?? 18083}`
      : health.isPending
        ? "连接中…"
        : health.data?.detail || "未就绪";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="topbar-left">
            <Link className="brand" to="/" aria-label="Ferry">
              <span className="brand-mark">
                <Sailboat size={16} strokeWidth={2} />
              </span>
              <span>Ferry</span>
            </Link>
            <nav className="top-nav" aria-label="主导航">
              {navigation.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
                >
                  <Icon size={15} strokeWidth={1.75} />
                  {label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="topbar-right">
            <div className="health-indicator" role="status" aria-live="polite">
              <span className={`status-dot ${dotClass}`} />
              <span>{healthLabel}</span>
            </div>
            <Tooltip content={mode === "dark" ? "切换浅色" : "切换深色"}>
              <IconButton
                size="1"
                variant="ghost"
                color="gray"
                aria-label={mode === "dark" ? "切换浅色" : "切换深色"}
                onClick={() => setMode(mode === "dark" ? "light" : "dark")}
              >
                {mode === "dark" ? <Sun size={15} /> : <Moon size={15} />}
              </IconButton>
            </Tooltip>
          </div>
        </div>
      </header>

      <main className="main-content" id="main" key={pathname}>
        <Suspense fallback={<Loading />}>
          <Routes>
            <Route path="/" element={<ProvidersPage />} />
            <Route path="/providers" element={<Navigate to="/" replace />} />
            <Route path="/catalog" element={<Navigate to="/" replace />} />
            <Route path="/clients" element={<HarnessPage />} />
            <Route path="/usage" element={<UsagePage />} />
            <Route
              path="*"
              element={
                <EmptyState
                  title="页面不存在"
                  action={
                    <Link to="/" className="btn-sec" style={{ textDecoration: "none" }}>
                      返回首页
                    </Link>
                  }
                />
              }
            />
          </Routes>
        </Suspense>
      </main>
    </div>
  );
}
