import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { modelsQuery } from "../../../api/queries";
import { useInvalidateProviderData } from "../provider-queries";
import { useModelEditing } from "./useModelEditing";
import type { Model } from "../types";
import {
  clearModelOverrides,
  deleteModel,
  overrideLabel,
  type ResetTarget,
  updateModelVisibility,
} from "./model-requests";

export function useModelCatalog(
  providerId: string | undefined,
  onNotice: (message: string) => void,
) {
  const invalidate = useInvalidateProviderData();
  const models = useQuery({
    ...modelsQuery,
    enabled: !!providerId,
    select: (list) => list.filter((item) => item.provider_id === providerId),
  });
  const editor = useModelEditing();
  const [resetting, setResetting] = useState<ResetTarget | null>(null);
  const [deleting, setDeleting] = useState<Model | null>(null);

  const visibility = useMutation({
    mutationFn: updateModelVisibility,
    onSuccess: invalidate,
  });

  const reset = useMutation({
    mutationFn: clearModelOverrides,
    onSuccess: async (_result, model) => {
      setResetting(null);
      editor.close();
      onNotice(`已清除${overrideLabel(model)}，按剩余来源重新合并元数据。`);
      await invalidate();
    },
  });

  const remove = useMutation({
    mutationFn: deleteModel,
    onSuccess: async () => {
      setDeleting(null);
      editor.close();
      onNotice("已删除模型路由。");
      await invalidate();
    },
  });

  return {
    models,
    editor,
    resetting,
    setResetting,
    deleting,
    setDeleting,
    visibility,
    reset,
    remove,
    mutationError: visibility.error || reset.error || remove.error,
    async finishEdit() {
      editor.close();
      onNotice("模型元数据已保存。");
      await invalidate();
    },
  };
}

export type ModelCatalog = ReturnType<typeof useModelCatalog>;
