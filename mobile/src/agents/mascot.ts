/**
 * What an agent's face is, read from the address the deployment gives for it.
 *
 * An agent without a picture wears a mascot the deployment draws
 * (olano/mascots.py), and the drawing's address holds the whole look:
 * `/api/mascots/<shape>?color=<hex>&v=<renderer>`. So the roster the app
 * already has is enough to know which shape and color are on.
 *
 * Pure, so `node --test` covers it.
 */

export interface MascotOptions {
  shapes: string[];
  /** Suggested colors, `#rrggbb`. Any other hex color is accepted too. */
  colors: string[];
  version: number;
}

export interface MascotLook {
  shape: string;
  color: string;
}

export type AgentFace = { kind: "mascot"; look: MascotLook } | { kind: "photo" } | { kind: "emoji" };

export function agentFace(avatarUrl: string | null | undefined): AgentFace {
  if (!avatarUrl) return { kind: "emoji" };
  const match = /^\/api\/mascots\/([a-z]+)\?(.*)$/.exec(avatarUrl);
  if (!match) return { kind: "photo" };
  const color = (new URLSearchParams(match[2]).get("color") ?? "").replace(/^#/, "").toLowerCase();
  return { kind: "mascot", look: { shape: match[1], color: `#${color}` } };
}

export function mascotPath(look: MascotLook, version: number): string {
  return `/api/mascots/${look.shape}?color=${look.color.replace(/^#/, "")}&v=${version}`;
}

/** Another look at random: both the shape and the color change when they can. */
export function shuffled(options: MascotOptions, look: MascotLook, random: () => number = Math.random): MascotLook {
  const pick = (items: string[], not: string) => {
    const others = items.filter((item) => item !== not);
    return others.length ? others[Math.floor(random() * others.length)] : not;
  };
  return { shape: pick(options.shapes, look.shape), color: pick(options.colors, look.color) };
}

export function shapeLabel(shape: string): string {
  return shape.slice(0, 1).toUpperCase() + shape.slice(1);
}
