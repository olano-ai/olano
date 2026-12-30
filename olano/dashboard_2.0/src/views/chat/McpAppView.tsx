// An MCP Apps screen under the tool call it belongs to: the HTML the MCP server
// declared for the tool, given the call's arguments and result.
//
// View-only. The official bridge (`@modelcontextprotocol/ext-apps`) speaks the
// protocol, built with no MCP client and no handler for anything a screen can
// ask for (call a tool, send a message, open a link, download, read a
// resource), so the bridge answers each of those with an error. The isolation
// itself is the frame's: see mcpAppSandbox.ts.

import { useEffect, useRef, useState } from "react";

import { api } from "../../core/api";
import { useT } from "../../core/i18n";
import { getTheme, LIGHT_THEMES } from "../../core/theme";
import {
  clampHeight,
  MAX_HEIGHT,
  parseToolArguments,
  SANDBOX,
  SHELL_HTML,
  START_HEIGHT,
} from "./mcpAppSandbox";
import { STR } from "./strings";
import type { ToolCall } from "./turnText";

// One screen serves every call of its tools and can weigh megabytes, so it is
// fetched once per page load. A failure is forgotten, so the next one retries.
const screens = new Map<string, Promise<string>>();

function loadScreen(agent: string, server: string, uri: string): Promise<string> {
  const path =
    `/api/agents/${encodeURIComponent(agent)}/mcp/ui-resource` +
    `?server=${encodeURIComponent(server)}&uri=${encodeURIComponent(uri)}`;
  let pending = screens.get(path);
  if (!pending) {
    pending = api.get<{ html: string }>(path).then((r) => r.html);
    pending.catch(() => screens.delete(path));
    screens.set(path, pending);
  }
  return pending;
}

/** The screens of a run of tool calls, in call order. */
export function McpAppViews({ agent, tools }: { agent: string; tools: ToolCall[] }) {
  return (
    <>
      {tools.map((c) => c.ui && <McpAppView key={c.id} agent={agent} call={c} ui={c.ui} />)}
    </>
  );
}

function McpAppView({
  agent,
  call,
  ui,
}: {
  agent: string;
  call: ToolCall;
  ui: NonNullable<ToolCall["ui"]>;
}) {
  const t = useT(STR);
  const frameRef = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(START_HEIGHT);
  const [failed, setFailed] = useState(false);
  const { name, args } = call;

  useEffect(() => {
    const frame = frameRef.current;
    const target = frame?.contentWindow;
    if (!frame || !target) return;
    let closed = false;
    let close = () => {};
    setFailed(false);

    void (async () => {
      const [{ AppBridge, PostMessageTransport }, html] = await Promise.all([
        import("@modelcontextprotocol/ext-apps/app-bridge"),
        loadScreen(agent, ui.server, ui.uri),
      ]);
      if (closed) return;
      const bridge = new AppBridge(
        null,
        { name: "olano", version: "1.0.0" },
        {},
        {
          hostContext: {
            theme: LIGHT_THEMES.includes(getTheme()) ? "light" : "dark",
            displayMode: "inline",
            availableDisplayModes: ["inline"],
            containerDimensions: { maxHeight: MAX_HEIGHT },
            platform: "web",
          },
        },
      );
      close = () => void bridge.close().catch(() => {});
      bridge.onsandboxready = () => {
        void bridge.sendSandboxResourceReady({ html, sandbox: SANDBOX });
      };
      bridge.oninitialized = () => {
        void bridge.sendToolInput({ arguments: parseToolArguments(args) });
        void bridge.sendToolResult(ui.result);
      };
      bridge.onsizechange = (size) => {
        const next = clampHeight(size.height);
        if (next !== null) setHeight(next);
      };
      await bridge.connect(new PostMessageTransport(target, target));
      // Only now that the bridge listens: the shell announces itself once.
      if (!closed) frame.srcdoc = SHELL_HTML;
    })().catch(() => {
      if (!closed) setFailed(true);
    });

    return () => {
      closed = true;
      close();
      frame.removeAttribute("srcdoc");
    };
  }, [agent, ui, args]);

  if (failed) return <div className="mcp-app muted">{t("mcpApp.failed", { name })}</div>;
  return (
    <figure className="mcp-app">
      <iframe
        ref={frameRef}
        className="mcp-app__frame"
        title={t("mcpApp.title", { name })}
        sandbox={SANDBOX}
        referrerPolicy="no-referrer"
        style={{ height }}
      />
      <figcaption className="muted">{t("mcpApp.source", { server: ui.server })}</figcaption>
    </figure>
  );
}
