import type { components } from "./schema";

type Failure = components["schemas"]["ErrorResponse"];

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: Failure["error"],
  ) {
    super(detail.message);
    this.name = "ApiError";
  }
}

function isFailure(value: unknown): value is Failure {
  if (!value || typeof value !== "object" || !("error" in value)) return false;
  const detail = value.error;
  return (
    !!detail &&
    typeof detail === "object" &&
    "message" in detail &&
    typeof detail.message === "string" &&
    "code" in detail &&
    typeof detail.code === "string"
  );
}

export async function api<T>(
  path: string,
  options: {
    method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
    body?: unknown;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  const response = await fetch(path, {
    method: options.method || "GET",
    signal: options.signal,
    credentials: "same-origin",
    cache: "no-store",
    headers:
      options.body === undefined
        ? { Accept: "application/json" }
        : { Accept: "application/json", "Content-Type": "application/json" },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    redirect: "error",
  });
  if (response.status === 204) return undefined as T;
  let data: unknown;
  try {
    data = await response.json();
  } catch (error) {
    if (options.signal?.aborted) throw error;
    if (response.ok) throw new Error("服务返回了无效的 JSON 响应。", { cause: error });
    data = null;
  }
  if (!response.ok) {
    throw new ApiError(
      response.status,
      isFailure(data)
        ? data.error
        : {
            code: "request_failed",
            message: `请求未成功（HTTP ${response.status}）`,
            fields: [],
          },
    );
  }
  // The generated OpenAPI types describe the trusted same-origin server boundary.
  return data as T;
}

export function queryString(values: Record<string, string | number | undefined | null>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  return params.size ? `?${params}` : "";
}
