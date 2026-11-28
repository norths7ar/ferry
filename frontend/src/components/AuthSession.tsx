import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { components } from "../api/schema";

type Status = components["schemas"]["ChatGPTStatus"];
type SessionPrompt = {
  method: NonNullable<components["schemas"]["LoginRequest"]["method"]>;
  prompt: components["schemas"]["LoginStarted"];
};
type Session = {
  prompt: SessionPrompt | null;
  updatePrompt: (prompt: SessionPrompt | null) => void;
};
const AuthSessionContext = createContext<Session | null>(null);

export function useAuthSession() {
  const session = useContext(AuthSessionContext);
  if (!session) throw new Error("AuthSessionProvider is required.");
  return session;
}

export function AuthSessionProvider({ children }: { children: ReactNode }) {
  const [prompt, setPrompt] = useState<SessionPrompt | null>(null);
  const updatePrompt = useCallback((next: SessionPrompt | null) => setPrompt(next), []);
  const value = useMemo(() => ({ prompt, updatePrompt }), [prompt, updatePrompt]);
  return (
    <AuthSessionContext.Provider value={value}>
      <AuthSessionObserver />
      {children}
    </AuthSessionContext.Provider>
  );
}

function AuthSessionObserver() {
  const { prompt, updatePrompt } = useAuthSession();
  const status = useQuery({
    queryKey: ["chatgpt"],
    queryFn: ({ signal }) => api<Status>("/api/chatgpt", { signal }),
    refetchInterval: (query) => (query.state.data?.flow_state === "pending" ? 2000 : 15000),
  });
  const flow = status.data?.flow_state;
  useEffect(() => {
    if (prompt && flow !== undefined && flow !== "pending") updatePrompt(null);
  }, [flow, prompt, updatePrompt]);
  return null;
}
