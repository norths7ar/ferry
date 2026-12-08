import { Box, Flex, Heading, Text } from "@radix-ui/themes";
import { Pencil, RefreshCw, Trash2 } from "lucide-react";
import { ProviderIcon } from "../../components/BrandIcons";
import { CopyablePill, StatusBadge } from "../../components/ui";
import { ChatGPTActions, ChatGPTAuthorization, ChatGPTStatusBadge } from "./auth/ChatGPTControls";
import type { ChatGPTAuth } from "./auth/useChatGPTAuth";
import { protocols } from "./provider-protocols";
import type { Provider } from "./types";

export function ProviderHeader({
  provider,
  auth,
  notice,
  refreshing,
  onRefresh,
  onEdit,
  onDelete,
}: {
  provider: Provider;
  auth: ChatGPTAuth;
  notice: string;
  refreshing: boolean;
  onRefresh: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const isChatGPT = provider.kind === "chatgpt";
  return (
    <Flex direction="column" gap="3">
      <Flex justify="between" align="start" gap="4" wrap="wrap">
        <Flex align="start" gap="3" className="workspace-heading">
          <Box pt="1">
            <ProviderIcon kind={provider.kind} size={24} />
          </Box>
          <Flex direction="column" gap="2" className="workspace-heading-content">
            <Flex align="center" gap="2" wrap="wrap">
              <Heading as="h1" size="5" weight="bold">
                {provider.name}
              </Heading>
              {isChatGPT ? (
                <ChatGPTStatusBadge auth={auth} />
              ) : (
                <>
                  <StatusBadge
                    tone={
                      provider.has_api_key
                        ? "good"
                        : provider.kind === "custom"
                          ? "neutral"
                          : "warn"
                    }
                  >
                    {provider.has_api_key
                      ? "已配置 Key"
                      : provider.kind === "custom"
                        ? "免 Key"
                        : "未配置 Key"}
                  </StatusBadge>
                  <StatusBadge tone="neutral">{protocols[provider.protocol]}</StatusBadge>
                </>
              )}
            </Flex>
            {isChatGPT ? (
              <Text size="2" color="gray">
                {auth.status?.account_label || "ChatGPT 订阅 · OpenAI Responses"}
              </Text>
            ) : (
              <CopyablePill value={provider.base_url} />
            )}
          </Flex>
        </Flex>

        <Flex gap="2" wrap="wrap" className="provider-header-actions">
          <button type="button" className="btn-sync" disabled={refreshing} onClick={onRefresh}>
            <RefreshCw size={13} className={refreshing ? "spin" : undefined} />
            刷新模型
          </button>

          {isChatGPT ? (
            <ChatGPTActions auth={auth} />
          ) : (
            <button type="button" className="btn-sec" onClick={onEdit}>
              <Pencil size={13} />
              编辑
            </button>
          )}

          <button type="button" className="btn-sec danger" onClick={onDelete}>
            <Trash2 size={14} />
            删除
          </button>
        </Flex>
      </Flex>

      {notice && (
        <Text size="2" color="gray" role="status">
          {notice}
        </Text>
      )}

      {isChatGPT && <ChatGPTAuthorization auth={auth} />}
    </Flex>
  );
}
