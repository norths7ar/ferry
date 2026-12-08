import { useEffect, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { Activity, Cable, Layers3 } from "lucide-react";
import { healthQuery } from "../api/health";
import { ThemeToggle } from "./ThemeToggle";

const navigation = [
  { to: "/", label: "用量与错误", icon: Activity },
  { to: "/providers", label: "提供商与模型", icon: Layers3 },
  { to: "/clients", label: "客户端接入", icon: Cable },
];

function ServiceStatus() {
  const health = useQuery(healthQuery);
  const tone = health.isError ? "bad" : health.data?.ok ? "ok" : health.isPending ? "idle" : "warn";
  const label = health.isError
    ? "服务未连接"
    : health.data?.ok
      ? `${window.location.hostname}:${health.data.port ?? (window.location.port || 18083)}`
      : health.isPending
        ? "连接中…"
        : health.data?.detail || "未就绪";
  return (
    <div className="health-indicator" role="status" aria-live="polite">
      <span className={`status-dot ${tone}`} />
      <span>{label}</span>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="topbar-left">
            <Link className="brand" to="/" aria-label="Ferry">
              <span className="brand-mark" aria-hidden="true" />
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
            <ServiceStatus />
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main className="main-content" id="main" key={pathname}>
        {children}
      </main>
    </div>
  );
}
