import { queryOptions } from "@tanstack/react-query";
import { api, queryString } from "../../api/client";
import type { components } from "../../api/schema";

export const REQUEST_PAGE_SIZE = 25;
type RequestFilters = {
  provider_id: string;
  model_id: string;
  status: string;
  start: string;
  end: string;
};

export function requestsQuery(filters: RequestFilters, offset: number) {
  return queryOptions({
    queryKey: ["requests", filters, offset],
    queryFn: ({ signal }) =>
      api<components["schemas"]["RequestPage"]>(
        `/api/requests${queryString({ ...filters, limit: REQUEST_PAGE_SIZE, offset })}`,
        { signal },
      ),
    refetchOnWindowFocus: !filters.end,
  });
}

export function requestSummaryQuery(filters: RequestFilters) {
  return queryOptions({
    queryKey: ["request-summary", filters],
    queryFn: ({ signal }) =>
      api<components["schemas"]["RequestSummary"]>(`/api/requests/summary${queryString(filters)}`, {
        signal,
      }),
    refetchOnWindowFocus: !filters.end,
  });
}

export function requestTrendQuery(filters: RequestFilters) {
  return queryOptions({
    queryKey: ["request-trend", filters],
    queryFn: ({ signal }) =>
      api<components["schemas"]["RequestBucket"][]>(`/api/requests/trend${queryString(filters)}`, {
        signal,
      }),
    refetchOnWindowFocus: !filters.end,
  });
}
