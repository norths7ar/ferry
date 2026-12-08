import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { chatgptQuery } from "../../../api/queries";
import type { components } from "../../../api/schema";
import type { LoginMethod } from "../types";

type SessionPrompt = {
  method: LoginMethod;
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

/** Preserve the in-memory authorization prompt while navigating between pages. */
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
  const status = useQuery(chatgptQuery);
  const flow = status.data?.flow_state;
  useEffect(() => {
    if (prompt && flow !== undefined && flow !== "pending") updatePrompt(null);
  }, [flow, prompt, updatePrompt]);
  return null;
}
