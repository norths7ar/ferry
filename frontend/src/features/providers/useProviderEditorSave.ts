import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { components } from "../../api/schema";
import { providerPath, refreshProviderModels } from "./provider-queries";
import type { Provider } from "./types";

type ProviderSave = {
  provider: Provider | null;
  kind: Provider["kind"];
  name: string;
  slug: string;
  destination: string;
  customUrl: string;
  effectiveUrl: string;
  protocol: Provider["protocol"];
  apiKey: string;
  clearKey: boolean;
  onKeyCommitted: () => void;
  onConnectionSaved: (id: string) => void;
  onSaved: (message: string, id: string) => Promise<void>;
};

export function useProviderEditorSave({
  provider,
  kind,
  name,
  slug,
  destination,
  customUrl,
  effectiveUrl,
  protocol,
  apiKey,
  clearKey,
  onKeyCommitted,
  onConnectionSaved,
  onSaved,
}: ProviderSave) {
  const [savedConnection, setSavedConnection] = useState<Provider | null>(null);
  const save = useMutation({
    mutationFn: async () => {
      const trimmedKey = apiKey.trim();
      const connection = { name: name.trim(), slug, base_url: effectiveUrl, protocol };
      let saved = savedConnection ?? provider;
      let connectionWritten = false;

      if (!saved) {
        saved = await api<Provider>("/api/providers", {
          method: "POST",
          body: {
            ...connection,
            kind,
            ...(destination && !customUrl.trim() ? { destination_id: destination } : {}),
          } satisfies components["schemas"]["ProviderCreate"],
        });
        connectionWritten = true;
      } else {
        // The address from ProviderView may be redacted. Never write it back unless edited.
        const changes: components["schemas"]["ProviderUpdate"] = {};
        if (connection.name !== saved.name.trim()) changes.name = connection.name;
        if (slug !== saved.slug) changes.slug = slug;
        if (effectiveUrl !== saved.base_url.trim()) changes.base_url = effectiveUrl;
        if (protocol !== saved.protocol) changes.protocol = protocol;
        if (Object.keys(changes).length) {
          saved = await api<Provider>(providerPath(saved.id), { method: "PATCH", body: changes });
          connectionWritten = true;
        }
      }
      if (connectionWritten) {
        // Keep the submitted values as the retry baseline, not a re-serialized URL.
        setSavedConnection({ ...saved, ...connection });
      }

      const result = provider ? "提供商已更新" : `已添加「${saved.name}」`;
      if (!clearKey && !trimmedKey) return { message: `${result}。`, id: saved.id };

      try {
        const keyPath = `${providerPath(saved.id)}/api-key`;
        if (clearKey) {
          await api<Provider>(keyPath, { method: "DELETE" });
          return { message: `${result}，API Key 已清除。`, id: saved.id };
        }
        await api<Provider>(keyPath, {
          method: "PUT",
          body: { api_key: trimmedKey } satisfies components["schemas"]["APIKeyInput"],
        });
      } catch (err) {
        const detail = err instanceof Error ? err.message : "请求未成功";
        if (connectionWritten) onConnectionSaved(saved.id);
        const prefix = connectionWritten || savedConnection ? `${result}，但` : "";
        throw new Error(`${prefix}未能确认 API Key 已${clearKey ? "清除" : "保存"}：${detail}`, {
          cause: err,
        });
      }

      onKeyCommitted();
      try {
        const refreshed = await refreshProviderModels(saved.id);
        return {
          message: `${result}，API Key 已保存并验证连通，发现 ${refreshed.length} 个模型。`,
          id: saved.id,
        };
      } catch (err) {
        const detail = err instanceof Error ? err.message : "无法连接上游";
        return {
          message: `${result}，API Key 已保存，但连通性验证失败：${detail}`,
          id: saved.id,
        };
      }
    },
    onSuccess: ({ message, id }) => onSaved(message, id),
  });

  return { save, savedConnection };
}
