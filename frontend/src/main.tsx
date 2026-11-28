import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Theme } from "@radix-ui/themes";
import "@radix-ui/themes/styles.css";
import "./styles.css";
import { App } from "./App";
import { AuthSessionProvider } from "./components/AuthSession";
import { ThemeModeProvider, useThemeMode } from "./components/ThemeContext";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 10000, retry: false, refetchOnWindowFocus: true },
    mutations: { retry: false },
  },
});

function ThemedRoot() {
  const { mode } = useThemeMode();
  return (
    <Theme appearance={mode} accentColor="gray" grayColor="sand" radius="medium" scaling="100%">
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
