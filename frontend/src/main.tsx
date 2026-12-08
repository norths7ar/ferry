import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Theme } from "@radix-ui/themes";
import "./styles/index.css";
import { App } from "./App";
import { AuthSessionProvider } from "./features/providers/auth/AuthSessionProvider";
import { ThemeModeProvider, useThemeMode } from "./app/ThemeContext";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 10000, retry: false, refetchOnWindowFocus: true },
    mutations: { retry: false },
  },
});

function ThemedRoot() {
  const { resolvedMode } = useThemeMode();
  return (
    <Theme
      appearance={resolvedMode}
      accentColor="cyan"
      grayColor="slate"
      radius="medium"
      scaling="100%"
    >
      <QueryClientProvider client={queryClient}>
        <AuthSessionProvider>
          <BrowserRouter>
            <App />
          </BrowserRouter>
        </AuthSessionProvider>
      </QueryClientProvider>
    </Theme>
  );
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing application root");
createRoot(root).render(
  <StrictMode>
    <ThemeModeProvider>
      <ThemedRoot />
    </ThemeModeProvider>
  </StrictMode>,
);
