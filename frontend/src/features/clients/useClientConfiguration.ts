import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../api/client";
import type { components } from "../../api/schema";
import type { ModelChoice } from "./available-models";
import { loadTarget, saveTarget, type Client } from "./client-config";
import { harnessStatusQuery } from "./queries";

type Preview = components["schemas"]["HarnessPreview"];
type Result = components["schemas"]["HarnessResult"];
type CodexOptions = components["schemas"]["CodexOptions"];
export type ClientOperation = Preview["operation"];

type PreviewRequest = { operation: ClientOperation; target_dir?: string; options?: CodexOptions };
type ReviewedChange = { preview: Preview; request: PreviewRequest };
type ModelDraft = { model?: string; subagentModel?: string };

function successMessage(result: Result): string {
  if (result.operation === "apply") return result.changed ? "接入配置已更新" : "配置已是最新";
  return result.changed ? "已恢复原配置" : "没有需要恢复的配置";
}

export function useClientConfiguration(client: Client, models: ModelChoice[]) {
  const queryClient = useQueryClient();
  const [target, setTarget] = useState(() => loadTarget(client));
  const [draft, setDraft] = useState<ModelDraft>({});
  const [reviewed, setReviewed] = useState<ReviewedChange | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [formError, setFormError] = useState<Error | null>(null);
  const targetDir = target.trim() || undefined;
  const status = useQuery(harnessStatusQuery(client, targetDir));
  function currentId(value: string | null | undefined) {
    if (!value || models.some((model) => model.id === value)) return value ?? "";
    return models.find((model) => model.routeId === value)?.id ?? value;
  }
  const model = draft.model ?? currentId(status.data?.model);
  const subagentModel = draft.subagentModel ?? currentId(status.data?.default_subagent_model);

  const previewMutation = useMutation({
    mutationFn: async (request: PreviewRequest): Promise<ReviewedChange> => {
      const preview = await api<Preview>(`/api/harness/${client}/preview`, {
        method: "POST",
        body: request,
      });
      return { preview, request };
    },
    onSuccess: setReviewed,
  });

  const commit = useMutation({
    mutationFn: ({ preview, request }: ReviewedChange) =>
      api<Result>(`/api/harness/${client}/${request.operation}`, {
        method: "POST",
        body: {
          target_dir: request.target_dir,
          revision: preview.revision,
          ...(request.options ? { options: request.options } : {}),
        },
      }),
    onSuccess: async (result, { request }) => {
      const { queryKey } = harnessStatusQuery(client, request.target_dir);
      await queryClient.cancelQueries({ queryKey, exact: true });
      queryClient.setQueryData(queryKey, result.status);
      setDraft({});
      setReviewed(null);
      setMessage(successMessage(result));
    },
    onError: () => setReviewed(null),
  });

  function clearFeedback() {
    setReviewed(null);
    setMessage(null);
    setFormError(null);
    previewMutation.reset();
    commit.reset();
  }

  function selectModel(patch: ModelDraft) {
    clearFeedback();
    setDraft((current) => ({ ...current, ...patch }));
  }

  function selectTarget(next: string) {
    clearFeedback();
    setDraft({});
    setTarget(next);
    saveTarget(client, next);
  }

  function requestPreview(operation: ClientOperation) {
    clearFeedback();
    const request: PreviewRequest = { target_dir: targetDir, operation };

    if (operation === "apply" && client === "codex") {
      if (!models.some((candidate) => candidate.id === model)) {
        setFormError(new Error("请先选择当前目录中的主模型。"));
        return;
      }
      if (
        draft.subagentModel &&
        !models.some((candidate) => candidate.id === draft.subagentModel)
      ) {
        setFormError(new Error("请选择当前目录中的子代理模型，或使用客户端原设置。"));
        return;
      }

      // Untouched optional settings are omitted; null explicitly restores the original setting.
      request.options = { model };
      if (draft.subagentModel !== undefined) {
        request.options.default_subagent_model = draft.subagentModel || null;
      }
    }

    previewMutation.mutate(request);
  }

  return {
    status,
    target,
    configPath: status.data?.config_path ?? targetDir ?? "默认目录",
    model,
    subagentModel,
    message,
    error: formError ?? previewMutation.error ?? commit.error,
    busy: previewMutation.isPending || commit.isPending || status.isFetching,
    pendingPreview: previewMutation.isPending ? previewMutation.variables.operation : null,
    preview: reviewed?.preview,
    committing: commit.isPending,
    selectModel,
    selectTarget,
    requestPreview,
    confirmPreview: () => {
      if (reviewed) commit.mutate(reviewed);
    },
    closePreview: () => setReviewed(null),
    refresh: () => {
      clearFeedback();
      void status.refetch();
    },
  };
}
