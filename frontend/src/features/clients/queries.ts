import { queryOptions } from "@tanstack/react-query";

import { api, queryString } from "../../api/client";
import type { components } from "../../api/schema";
import type { Client } from "./client-config";

type HarnessStatus = components["schemas"]["HarnessStatus"];

export function harnessStatusQuery(client: Client, targetDir?: string) {
  return queryOptions({
    queryKey: ["harness", client, targetDir ?? null],
    queryFn: ({ signal }) =>
      api<HarnessStatus>(`/api/harness/${client}${queryString({ target_dir: targetDir })}`, {
        signal,
      }),
  });
}
