import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useInvalidateProviderData } from "../provider-queries";
import type { Model } from "../types";
import {
  clearModelOverrides,
  deleteModel,
  overrideLabel,
  providerModelsQuery,
  updateModelVisibility,
} from "./model-requests";

export function useModelCatalog(
  providerId: string | undefined,
  onNotice: (message: string) => void,
) {
  const invalidate = useInvalidateProviderData();
  const models = useQuery(providerModelsQuery(providerId));
  const [editing, setEditing] = useState<Model | "new" | null>(null);
  const [resetting, setResetting] = useState<Model | null>(null);
  const [deleting, setDeleting] = useState<Model | null>(null);

  const visibility = useMutation({
    mutationFn: updateModelVisibility,
    onSuccess: invalidate,
  });

  const reset = useMutation({
    mutationFn: clearModelOverrides,
    onSuccess: async (_result, model) => {
      setResetting(null);
      setEditing(null);
      onNotice(`已清除${overrideLabel(model)}，按剩余来源重新合并元数据。`);
      await invalidate();
    },
  });

  const remove = useMutation({
    mutationFn: deleteModel,
    onSuccess: async () => {
      setDeleting(null);
      onNotice("已删除模型路由。");
      await invalidate();
    },
  });

  return {
    models,
    editing,
    setEditing,
    resetting,
    setResetting,
    deleting,
    setDeleting,
    visibility,
    reset,
    remove,
    mutationError: visibility.error || reset.error || remove.error,
    async finishEdit() {
      setEditing(null);
      onNotice("模型元数据已保存。");
      await invalidate();
    },
  };
}

export type ModelCatalog = ReturnType<typeof useModelCatalog>;
