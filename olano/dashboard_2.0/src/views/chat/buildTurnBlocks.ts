// The order a reply is drawn in: tool cards and text spans interleaved as the
// turn actually ran. The store keeps the assistant's text as `segments`
// (sessionStore.Msg — each span knows the last tool call that ran before it);
// this folds those against the message's tool list into render blocks. Pure,
// so turnBlocks.test.ts runs it under node:test.

import type { ToolCall, TurnPosition, TurnSegment } from "./turnText";

/**
 * `approval` is an approval card, by its index in the message's `approvals`
 * (the renderer still owns the card and its decide callback).
 */
export type TurnBlock =
  | { kind: "text"; text: string }
  | { kind: "tools"; tools: ToolCall[] }
  | { kind: "approval"; index: number };

/** What `buildTurnBlocks` reads off an approval: where in the turn it arrived. */
export interface PlacedApproval {
  at?: TurnPosition;
}

function stripWs(s: string): string {
  return s.replace(/\s+/g, "");
}

// Segments are a view over `body`; if they no longer add up to it, trust the
// body — losing the interleaving is a layout nit, losing text is not.
function segmentsCover(segments: TurnSegment[], body: string): boolean {
  let joined = "";
  for (const s of segments) joined += s.text;
  return stripWs(joined) === stripWs(body);
}

/**
 * With no segments (a live message before its first chunk, a row from an older
 * runtime): every tool card first, then the whole body — today's layout. With
 * segments: walk them in order; a span whose `after` names a tool emits the
 * tools from the cursor through that tool first (an unknown id flushes every
 * tool still pending — a tool is never dropped), then the span's text.
 * Whitespace-only spans (the `\n\n` separator the runner yields when text
 * resumes after a tool) draw nothing; adjacent text spans with no tool between
 * them join into one block so a paragraph is never split for no reason.
 * Tools left after the last span close the turn as a final tools block.
 *
 * Approval cards are drawn where their frame arrived (`at`): as soon as the
 * tools and spans that preceded them have been drawn, splitting a run of tool
 * cards if the card arrived inside it. So the card sits next to the call it
 * gated, above the text the agent wrote once it was answered, instead of
 * under the whole reply. A card with no position (or one whose position is
 * never reached, e.g. segments that fell back to the body) closes the turn,
 * in arrival order.
 */
export function buildTurnBlocks(
  tools: ToolCall[],
  segments: TurnSegment[] | undefined,
  body: string,
  approvals: readonly PlacedApproval[] = [],
): TurnBlock[] {
  const out: TurnBlock[] = [];
  const fallback = !segments || segments.length === 0 || !segmentsCover(segments, body);
  const spans: TurnSegment[] = fallback ? [] : (segments as TurnSegment[]);
  let cursor = 0;
  let drawnSpans = 0;
  let nextApproval = 0;
  // Approvals are placed in arrival order, so a later card never jumps ahead of
  // an earlier one. In the fallback layout only cards that arrived before any
  // text are placed among the tools; the rest follow the body.
  const ready = (ap: PlacedApproval, upTo: number): boolean =>
    !!ap.at && ap.at.tools <= upTo && ap.at.segments <= drawnSpans;
  const drain = (upTo: number): void => {
    while (nextApproval < approvals.length && ready(approvals[nextApproval], upTo)) {
      out.push({ kind: "approval", index: nextApproval++ });
    }
  };
  // Emit tools [cursor, end), stopping at each approval that arrived in between.
  const flushTools = (end: number): void => {
    while (cursor < end) {
      const ap = approvals[nextApproval];
      let stop = end;
      if (ap?.at && ap.at.segments <= drawnSpans && ap.at.tools > cursor && ap.at.tools < end) stop = ap.at.tools;
      out.push({ kind: "tools", tools: tools.slice(cursor, stop) });
      cursor = stop;
      drain(cursor);
    }
  };

  drain(cursor);
  for (const seg of spans) {
    if (seg.after !== null && cursor < tools.length) {
      let end = tools.length;
      for (let i = cursor; i < tools.length; i++) {
        if (tools[i].id === seg.after) {
          end = i + 1;
          break;
        }
      }
      flushTools(end);
    }
    drain(cursor);
    if (seg.text.trim()) {
      const last = out[out.length - 1];
      if (last && last.kind === "text") last.text += seg.text;
      else out.push({ kind: "text", text: seg.text });
    }
    drawnSpans++;
    drain(cursor);
  }
  flushTools(tools.length);
  if (fallback && body.trim()) out.push({ kind: "text", text: body });
  while (nextApproval < approvals.length) out.push({ kind: "approval", index: nextApproval++ });
  return out;
}
