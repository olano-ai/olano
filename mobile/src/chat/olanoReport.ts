/**
 * A reported reply's copy for Olano (cloud repository,
 * POST /api/v1/mobile/reports).
 *
 * Report has always gone to the deployment's administrators
 * (`POST /api/chat/feedback`). Google Play's AI-Generated Content policy wants
 * offensive AI output reportable to the app's developer from inside the app,
 * and on a self-hosted deployment Olano would otherwise never hear of it, so
 * the same tap now sends this copy too. The report sheet says so before the
 * person picks a reason. It carries what they chose to send and nothing that
 * identifies them: the reason, the reply's text, the agent's name, the
 * deployment's host, and the app's version and platform.
 *
 * The native shells allow exactly this one POST off the deployment
 * (OlanoHttpPlugin.isOlanoCloud / ServerUrl.isOlanoCloud), without cookies.
 */

import { hostOf } from "../address.ts";

export const OLANO_REPORTS_URL = "https://cloud.olano.ai/api/v1/mobile/reports";
/** The cloud keeps at most this much of a reply; sending more would only be cut there. */
export const MAX_REPORTED_CHARS = 8000;

export interface OlanoReport {
  reason: string;
  reply: string;
  origin: string;
  agent?: string;
  appVersion?: string;
  platform?: "ios" | "android" | "web";
}

/** The JSON body, or null when there is no reply text to report. */
export function olanoReportBody(report: OlanoReport): string | null {
  const reply = report.reply.trim();
  if (!reply) return null;
  return JSON.stringify({
    reason: report.reason,
    reply: reply.slice(0, MAX_REPORTED_CHARS),
    deployment: hostOf(report.origin),
    agent: report.agent || undefined,
    // "dev" (a browser build) is not a version the cloud accepts; leave it out.
    appVersion: report.appVersion && /^\d+(\.\d+){0,3}$/.test(report.appVersion) ? report.appVersion : undefined,
    platform: report.platform,
  });
}

export type Post = (url: string, body: string) => Promise<{ status: number }>;

/** Sends the copy; rejects on anything but a 2xx so the caller can tell. */
export async function sendOlanoReport(report: OlanoReport, post: Post): Promise<void> {
  const body = olanoReportBody(report);
  if (!body) throw new Error("Nothing to report");
  const { status } = await post(OLANO_REPORTS_URL, body);
  if (status < 200 || status >= 300) throw new Error(`Report not accepted (${status})`);
}

/**
 * Reports to the deployment and to Olano at once. Succeeds when either copy
 * landed (the person's report reached someone who can act on it); rejects
 * only when both failed.
 */
export async function reportEverywhere(toDeployment: () => Promise<unknown>, toOlano: () => Promise<void>): Promise<void> {
  const [deployment, olano] = await Promise.allSettled([toDeployment(), toOlano()]);
  if (deployment.status === "rejected" && olano.status === "rejected") throw deployment.reason;
}
