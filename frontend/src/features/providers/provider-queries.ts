import { queryOptions, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { chatgptQuery, modelsQuery, providersQuery } from "../../api/queries";
import type { components } from "../../api/schema";
import type { Model, Preset } from "./types";

export const presetsQuery = queryOptions({
  queryKey: ["presets"],
  queryFn: ({ signal }) => api<Preset[]>("/api/providers/presets", { signal }),
});

export function providerPath(providerId: string) {
  return `/api/providers/${encodeURIComponent(providerId)}`;
}

export function keyPreviewQuery(providerId?: string, isChatGPT = false) {
  return queryOptions({
    queryKey: ["provider-key-preview", providerId],
    enabled: !!providerId && !isChatGPT,
    queryFn: ({ signal }) =>
      api<components["schemas"]["APIKeyView"]>(`${providerPath(providerId ?? "")}/api-key`, {
        signal,
      }),
    gcTime: 0,
    retry: false,
  });
}

export function refreshProviderModels(providerId: string) {
  return api<Model[]>(`${providerPath(providerId)}/models/refresh`, { method: "POST" });
}

/** Connection and directory writes also affect the selectors on other management pages. */
export function useInvalidateProviderData() {
  const client = useQueryClient();
  return async () => {
    await Promise.all(
      [
        providersQuery.queryKey,
        presetsQuery.queryKey,
        modelsQuery.queryKey,
        chatgptQuery.queryKey,
        ["harness"],
      ].map((queryKey) => client.invalidateQueries({ queryKey })),
    );
  };
}
