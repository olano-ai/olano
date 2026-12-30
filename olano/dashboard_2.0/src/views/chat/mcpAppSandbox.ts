// The page an MCP Apps screen is drawn in. Pure strings and numbers, so the
// rules can be tested under node:test without a browser.
//
// Two nested frames, the "sandbox proxy" layout of the MCP Apps spec:
//
//   dashboard > shell (ours, below) > screen (the MCP server's HTML)
//
// Both have an opaque origin (`sandbox="allow-scripts"`, never
// `allow-same-origin`), so neither can read the dashboard's page, cookies or
// storage. The shell exists for its Content-Security-Policy: the screen
// inherits it, and `frame-src 'none'` on the shell also stops the screen from
// navigating itself to an outside address, which a policy inside the screen's
// own document could not do.

/** The only sandbox permission either frame gets. */
export const SANDBOX = "allow-scripts";

// The domains a screen asks for in its `_meta.ui.csp` are deliberately not
// honoured in this view-only version: a screen draws what it was given.
export const SCREEN_CSP = [
  "default-src 'none'",
  "script-src 'unsafe-inline'",
  "style-src 'unsafe-inline'",
  "img-src data: blob:",
  "font-src data:",
  "media-src data: blob:",
  "connect-src 'none'",
  "frame-src 'none'",
  "worker-src 'none'",
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

// Relays messages between the dashboard and the screen, each side checked by
// window identity. The screen may not send the `sandbox-` messages, which are
// the shell's own.
const SHELL_SCRIPT = `
(function () {
  var screen = document.createElement("iframe");
  screen.setAttribute("sandbox", "${SANDBOX}");
  var loaded = false;
  addEventListener("message", function (event) {
    var data = event.data;
    if (!data || typeof data !== "object") return;
    if (event.source === parent) {
      if (data.method === "ui/notifications/sandbox-resource-ready") {
        if (loaded) return;
        loaded = true;
        screen.srcdoc = String(data.params.html);
        document.body.appendChild(screen);
      } else if (loaded) {
        screen.contentWindow.postMessage(data, "*");
      }
    } else if (loaded && event.source === screen.contentWindow) {
      if (String(data.method || "").indexOf("ui/notifications/sandbox-") === 0) return;
      parent.postMessage(data, "*");
    }
  });
  parent.postMessage(
    { jsonrpc: "2.0", method: "ui/notifications/sandbox-proxy-ready", params: {} },
    "*"
  );
})();
`;

/** The shell document, for the outer frame's `srcdoc`. */
export const SHELL_HTML =
  `<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="${SCREEN_CSP}">` +
  "<style>html,body{margin:0;height:100%;overflow:hidden}iframe{display:block;border:0;width:100%;height:100%}</style>" +
  `</head><body><script>${SHELL_SCRIPT}</script></body></html>`;

export const MIN_HEIGHT = 80;
export const MAX_HEIGHT = 720;
export const START_HEIGHT = 240;

/** The height a screen asked for, kept within what a chat can give it. */
export function clampHeight(asked: unknown): number | null {
  if (typeof asked !== "number" || !Number.isFinite(asked)) return null;
  return Math.min(MAX_HEIGHT, Math.max(MIN_HEIGHT, Math.ceil(asked)));
}

/** A call's streamed JSON arguments as the object a screen expects. */
export function parseToolArguments(args: string): Record<string, unknown> {
  try {
    const parsed: unknown = JSON.parse(args);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
  } catch {
    // Cut short or empty: the screen still gets the result.
  }
  return {};
}
