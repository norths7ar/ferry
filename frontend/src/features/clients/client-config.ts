import type { components } from "../../api/schema";

export type Client = components["schemas"]["Client"];

export const clientNames: Record<Client, string> = { codex: "Codex", dsh: "DeepSeek Harness" };

function targetKey(client: Client): string {
  return `ferry.harness.draft.v1.${client}`;
}

export function loadTarget(client: Client): string {
  try {
    const saved = JSON.parse(window.localStorage.getItem(targetKey(client)) ?? "null") as {
      target?: unknown;
    } | null;
    return typeof saved?.target === "string" ? saved.target : "";
  } catch {
    return "";
  }
}

export function saveTarget(client: Client, target: string) {
  try {
    window.localStorage.setItem(targetKey(client), JSON.stringify({ target }));
  } catch {
    // The selected directory still applies for the current visit.
  }
}
