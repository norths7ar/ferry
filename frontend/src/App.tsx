import { lazy, Suspense } from "react";
import { Link, Route, Routes } from "react-router";
import { AppShell } from "./app/AppShell";
import { EmptyState, Loading } from "./components/ui";
import { UsagePage } from "./features/usage/UsagePage";

const ClientsPage = lazy(() =>
  import("./features/clients/ClientsPage").then((module) => ({ default: module.ClientsPage })),
);
const ProvidersPage = lazy(() =>
  import("./features/providers/ProvidersPage").then((module) => ({
    default: module.ProvidersPage,
  })),
);

export function App() {
  return (
    <AppShell>
      <Suspense fallback={<Loading />}>
        <Routes>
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
        </Routes>
      </Suspense>
    </AppShell>
  );
}
