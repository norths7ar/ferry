import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../../api/client";
import { chatgptQuery } from "../../../api/queries";
import type { components } from "../../../api/schema";
import type { ChatGPTStatus, LoginMethod } from "../types";
import { useInvalidateProviderData } from "../provider-queries";
import { useAuthSession } from "./AuthSessionProvider";

export function useChatGPTAuth(
  onSelectProvider: (id: string) => void,
  onNotice: (message: string) => void,
) {
  const client = useQueryClient();
  const invalidate = useInvalidateProviderData();
  const { prompt, updatePrompt } = useAuthSession();
  const { data: status } = useQuery(chatgptQuery);
  const [logoutOpen, setLogoutOpen] = useState(false);
  const [callbackUrl, setCallbackUrl] = useState("");

  const login = useMutation({
    mutationFn: async ({ method, slug }: { method: LoginMethod; slug?: string }) => {
      updatePrompt(null);
      setCallbackUrl("");
      onNotice("");
      const result = await api<components["schemas"]["LoginStarted"]>("/api/chatgpt/login", {
        method: "POST",
        body: {
          method,
          slug,
          open_browser: method === "browser",
        } satisfies components["schemas"]["LoginRequest"],
      });
      client.setQueryData(chatgptQuery.queryKey, result.status);
      updatePrompt({ method, prompt: result });
      return result.status.provider_id;
    },
    onSuccess: async (providerId) => {
      if (providerId) onSelectProvider(providerId);
      await invalidate();
    },
  });

  const callback = useMutation({
    mutationFn: async () => {
      const value = callbackUrl.trim();
      setCallbackUrl("");
      await api<ChatGPTStatus>("/api/chatgpt/callback", {
        method: "POST",
        body: { callback_url: value } satisfies components["schemas"]["CallbackRequest"],
      });
    },
    onSettled: invalidate,
  });

  const action = useMutation({
    mutationFn: async (action: "cancel" | "logout") => {
      await api<ChatGPTStatus>(`/api/chatgpt/${action}`, { method: "POST" });
      updatePrompt(null);
      setCallbackUrl("");
      setLogoutOpen(false);
      onNotice(action === "logout" ? "已登出 ChatGPT 订阅。" : "");
    },
    onSettled: invalidate,
  });

  const pending = status?.flow_state === "pending";
  return {
    status,
    pending,
    prompt: pending ? prompt : null,
    login,
    callback,
    action,
    error: login.error || callback.error || action.error,
    logoutOpen,
    setLogoutOpen,
    callbackUrl,
    setCallbackUrl,
  };
}

export type ChatGPTAuth = ReturnType<typeof useChatGPTAuth>;
