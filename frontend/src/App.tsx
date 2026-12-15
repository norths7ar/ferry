import { lazy, Suspense } from "react";
import { createBrowserRouter, createRoutesFromElements, Link, Outlet, Route } from "react-router";
import { AppShell } from "./app/AppShell";
import { EmptyState, Loading } from "./components/ui";

const UsagePage = lazy(() =>
  import("./features/usage/UsagePage").then((module) => ({ default: module.UsagePage })),
);

const ClientsPage = lazy(() =>
  import("./features/clients/ClientsPage").then((module) => ({ default: module.ClientsPage })),
);
const ProvidersPage = lazy(() =>
  import("./features/providers/ProvidersPage").then((module) => ({
    default: module.ProvidersPage,
  })),
);

export const router = createBrowserRouter(
  createRoutesFromElements(
    <Route
      element={
        <AppShell>
          <Suspense fallback={<Loading />}>
            <Outlet />
          </Suspense>
        </AppShell>
      }
    >
      <Route path="/" element={<UsagePage />} />
      <Route path="/providers" element={<ProvidersPage />} />
      <Route path="/clients" element={<ClientsPage />} />
      <Route
        path="*"
        element={
          <EmptyState
            title="页面不存在"
            action={
              <Link to="/" className="btn-sec">
                返回用量页
              </Link>
            }
          />
        }
      />
    </Route>,
  ),
);
