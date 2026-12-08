import { queryOptions } from "@tanstack/react-query";
import { api } from "./client";
import type { components } from "./schema";

type Provider = components["schemas"]["ProviderView"];
type Model = components["schemas"]["ModelView"];
type ChatGPTStatus = components["schemas"]["ChatGPTStatus"];

export const providersQuery = queryOptions({
  queryKey: ["providers"],
  queryFn: ({ signal }) => api<Provider[]>("/api/providers", { signal }),
});

export const modelsQuery = queryOptions({
  queryKey: ["models"],
  queryFn: ({ signal }) => api<Model[]>("/api/models", { signal }),
});

export const chatgptQuery = queryOptions({
  queryKey: ["chatgpt"],
  queryFn: ({ signal }) => api<ChatGPTStatus>("/api/chatgpt", { signal }),
  refetchInterval: (query) => (query.state.data?.flow_state === "pending" ? 2000 : 15000),
});
