import { Callout, Code, Flex, Link, Text, TextField } from "@radix-ui/themes";
import { ExternalLink, LogIn, LogOut, Square } from "lucide-react";
import { ConfirmDialog, StatusBadge } from "../../../components/ui";
import type { ChatGPTAuth } from "./useChatGPTAuth";

export function ChatGPTStatusBadge({ auth }: { auth: ChatGPTAuth }) {
  const { status, pending } = auth;
  return (
    <StatusBadge
      tone={
        status?.logged_in && !status.needs_reauth
          ? "good"
          : pending || status?.needs_reauth
            ? "warn"
            : "neutral"
      }
    >
      {pending
        ? "等待授权"
        : status?.needs_reauth
          ? "需重新登录"
          : status?.logged_in
            ? "已登录"
            : "未登录"}
    </StatusBadge>
  );
}

export function ChatGPTActions({ auth }: { auth: ChatGPTAuth }) {
  const { status, pending, login, action, setLogoutOpen } = auth;
  return (
    <>
      <button
        type="button"
        className={status?.logged_in ? "btn-sec" : "btn-primary"}
        disabled={login.isPending || pending}
        onClick={() => login.mutate({ method: "browser" })}
      >
        <LogIn size={13} />
        {status?.logged_in ? "重新授权" : "浏览器登录"}
      </button>
      <button
        type="button"
        className="btn-sec"
        disabled={login.isPending || pending}
        onClick={() => login.mutate({ method: "device" })}
      >
        设备码
      </button>
      {pending && (
        <button type="button" className="btn-sec" onClick={() => action.mutate("cancel")}>
          <Square size={12} />
          取消
        </button>
      )}
      {status?.logged_in && (
        <button type="button" className="btn-sec" onClick={() => setLogoutOpen(true)}>
          <LogOut size={13} />
          登出
        </button>
      )}
    </>
  );
}

export function ChatGPTAuthorization({ auth }: { auth: ChatGPTAuth }) {
  const { status, pending, prompt, login, callback, callbackUrl, setCallbackUrl } = auth;
  const expanded = login.isPending || pending;
  return (
    <>
      {status?.error && (
        <Callout.Root color="amber" size="1">
          <Callout.Text>{status.error}</Callout.Text>
        </Callout.Root>
      )}
      <div
        className="provider-auth-reveal"
        data-open={expanded}
        aria-hidden={!expanded}
        inert={!expanded}
      >
        <div className="provider-auth-clip">
          <Flex direction="column" gap="3" className="provider-auth-content">
            {prompt ? (
              <Flex align="center" gap="4" wrap="wrap">
                <Link
                  href={prompt.prompt.authorization_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  size="2"
                >
                  打开授权页面 <ExternalLink size={12} />
                </Link>
                {prompt.prompt.user_code && (
                  <Text size="2">
                    设备码：<Code size="3">{prompt.prompt.user_code}</Code>
                  </Text>
                )}
              </Flex>
            ) : (
              <Text size="2" color="amber">
                {login.isPending ? "正在准备授权…" : "正在等待授权完成"}
              </Text>
            )}
            {prompt?.method === "browser" && (
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  callback.mutate();
                }}
              >
                <Flex gap="2" align="end" wrap="wrap">
                  <div className="provider-callback-field">
                    <TextField.Root
                      type="password"
                      autoComplete="off"
                      value={callbackUrl}
                      onChange={(event) => setCallbackUrl(event.target.value)}
                      placeholder="自动回调失败时可粘贴完整 localhost:1455 回调地址…"
                      aria-label="浏览器回调地址"
                    />
                  </div>
                  <button
                    type="submit"
                    className="btn-sec"
                    disabled={!callbackUrl.trim() || callback.isPending}
                  >
                    提交回调
                  </button>
                </Flex>
              </form>
            )}
          </Flex>
        </div>
      </div>
    </>
  );
}

export function ChatGPTLogoutDialog({ auth }: { auth: ChatGPTAuth }) {
  return (
    <ConfirmDialog
      open={auth.logoutOpen}
      onOpenChange={auth.setLogoutOpen}
      title="登出 ChatGPT 订阅？"
      description="将移除 Ferry 保存的授权令牌，不影响 Codex 自身登录。"
      confirmLabel="登出"
      pending={auth.action.isPending}
      error={auth.action.error}
      onConfirm={() => auth.action.mutate("logout")}
    />
  );
}
