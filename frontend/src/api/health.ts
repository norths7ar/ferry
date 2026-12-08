import { queryOptions } from "@tanstack/react-query";

// /health belongs to the service lifecycle contract, outside the management OpenAPI schema.
type HealthSnapshot = { ok: boolean; port?: number; detail?: string };

async function fetchHealth(signal: AbortSignal): Promise<HealthSnapshot> {
  const response = await fetch("/health", {
    signal,
    cache: "no-store",
    credentials: "same-origin",
  });
  const data: unknown = await response.json();
  if (data && typeof data === "object" && "ok" in data && typeof data.ok === "boolean") {
    return {
      ok: response.ok && data.ok,
      port: "port" in data && typeof data.port === "number" ? data.port : undefined,
      detail: "detail" in data && typeof data.detail === "string" ? data.detail : undefined,
    };
  }
  throw new Error("服务状态响应无效");
}

export const healthQuery = queryOptions({
  queryKey: ["health"],
  queryFn: ({ signal }) => fetchHealth(signal),
  refetchInterval: 15000,
  retry: false,
});
