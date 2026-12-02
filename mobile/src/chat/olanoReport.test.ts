import assert from "node:assert/strict";
import { test } from "node:test";

import { MAX_REPORTED_CHARS, OLANO_REPORTS_URL, olanoReportBody, reportEverywhere, sendOlanoReport } from "./olanoReport.ts";

const REPORT = {
  reason: "Offensive or harmful",
  reply: "  An answer.  ",
  origin: "https://acme.olano.run",
  agent: "Merli",
  appVersion: "1.0.0",
  platform: "ios" as const,
};

test("the body carries the reply, the host and the app, and nothing about the person", () => {
  const body = JSON.parse(olanoReportBody(REPORT) ?? "null");
  assert.deepEqual(body, {
    reason: "Offensive or harmful",
    reply: "An answer.",
    deployment: "acme.olano.run",
    agent: "Merli",
    appVersion: "1.0.0",
    platform: "ios",
  });
});

test("a self-hosted origin keeps its port; a long reply is cut; a dev version is left out", () => {
  const body = JSON.parse(
    olanoReportBody({ ...REPORT, origin: "https://agents.example.com:8443", reply: "x".repeat(MAX_REPORTED_CHARS + 10), appVersion: "dev" }) ?? "null",
  );
  assert.equal(body.deployment, "agents.example.com:8443");
  assert.equal(body.reply.length, MAX_REPORTED_CHARS);
  assert.equal("appVersion" in body, false);
  assert.equal(olanoReportBody({ ...REPORT, reply: "   " }), null);
});

test("sendOlanoReport posts to the one allowed URL and rejects on a non-2xx", async () => {
  const calls: string[] = [];
  await sendOlanoReport(REPORT, async (url) => {
    calls.push(url);
    return { status: 201 };
  });
  assert.deepEqual(calls, [OLANO_REPORTS_URL]);
  await assert.rejects(sendOlanoReport(REPORT, async () => ({ status: 503 })));
  await assert.rejects(sendOlanoReport({ ...REPORT, reply: "" }, async () => ({ status: 201 })));
});

test("reportEverywhere succeeds when either copy lands and fails only when both do", async () => {
  const ok = async () => undefined;
  const fail = async () => {
    throw new Error("down");
  };
  await reportEverywhere(ok, ok);
  await reportEverywhere(fail, ok);
  await reportEverywhere(ok, fail);
  await assert.rejects(reportEverywhere(fail, fail), /down/);
});
