/**
 * Reporting a reply: to the deployment's administrators and to Olano in one
 * tap (src/chat/olanoReport.ts says why both).
 */

import { reportEverywhere, sendOlanoReport, type Post } from "../chat/olanoReport.ts";
import { getTransport } from "../net/transport.ts";
import { appInfo, isNative, platform } from "../native/shell.ts";
import { currentApi, session } from "./session.ts";

const TIMEOUT_MS = 15_000;

/** Cookieless, like the config read: natively through OlanoHttp's one allowed POST, else fetch(). */
const post: Post = async (url, body) => {
  const headers = { "Content-Type": "application/json", Accept: "application/json" };
  if (isNative()) {
    const response = await getTransport().request(url, { method: "POST", headers, body, timeoutMs: TIMEOUT_MS });
    return { status: response.status };
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(url, { method: "POST", credentials: "omit", cache: "no-store", headers, body, signal: controller.signal });
    return { status: response.status };
  } finally {
    clearTimeout(timer);
  }
};

export interface ReplyReport {
  agent: string;
  threadId: string;
  turnId: string;
  reason: string;
  /** The reply's text, sent to Olano. */
  reply: string;
}

export function reportReply(report: ReplyReport): Promise<void> {
  const origin = session.get().origin;
  return reportEverywhere(
    () => currentApi().reportReply(report.agent, report.threadId, report.turnId, report.reason),
    async () => {
      if (!origin) throw new Error("Not connected");
      const info = await appInfo();
      await sendOlanoReport(
        { reason: report.reason, reply: report.reply, origin, agent: report.agent, appVersion: info.version, platform: platform() },
        post,
      );
    },
  );
}
