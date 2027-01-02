// The shape and color of an agent's mascot, for both shells: the Avatar card on
// an agent's Overview tab and the profile panel in the simple view.
//
// The drawings, the shapes and the suggested colors all come from the runtime
// (olano/mascots.py), so this file never holds a second copy of any of them.

import { useEffect, useRef, useState } from "react";
import { Shuffle } from "lucide-react";
import { api, ApiError } from "../../core/api";
import { useT } from "../../core/i18n";
import { useToast } from "../../ui/toast";
import { ConfirmModal } from "./Modal";
import { MASCOT_STR } from "./mascotStrings";

export interface Mascot {
  enabled?: boolean;
  shape?: string | null;
  color?: string | null;
}

interface Options {
  shapes: string[];
  colors: string[];
  version: number;
}

const isMascot = (url?: string | null) => !!url && url.startsWith("/api/mascots/");

function pick<T>(items: T[], not?: T): T {
  const pool = items.length > 1 ? items.filter((i) => i !== not) : items;
  return pool[Math.floor(Math.random() * pool.length)];
}

export function MascotPicker({
  agentName,
  avatarUrl,
  mascot,
  onChanged,
}: {
  agentName: string;
  avatarUrl?: string | null;
  mascot?: Mascot | null;
  /** Reload whatever holds the agent: its `avatar_url` has changed. */
  onChanged: () => void;
}) {
  const t = useT(MASCOT_STR);
  const toast = useToast();
  const [options, setOptions] = useState<Options | null>(null);
  const [look, setLook] = useState<Mascot>(mascot ?? {});
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  // A color input reports every step of a drag; only where it stops is saved.
  const settle = useRef<number | undefined>(undefined);

  useEffect(() => {
    let live = true;
    api
      .get<Options>("/api/mascots")
      .then((o) => live && setOptions(o))
      .catch(() => {});
    return () => {
      live = false;
      window.clearTimeout(settle.current);
    };
  }, []);

  const { enabled, shape, color } = mascot ?? {};
  useEffect(() => setLook({ enabled, shape, color }), [agentName, enabled, shape, color]);

  const photo = !!avatarUrl && !isMascot(avatarUrl);
  const path = `/api/agents/${encodeURIComponent(agentName)}`;

  async function save(patch: Mascot) {
    window.clearTimeout(settle.current);
    const before = look;
    setLook({ ...look, ...patch });
    try {
      await api.put(`${path}/mascot`, patch);
      onChanged();
    } catch (e) {
      setLook(before);
      toast.push(e instanceof ApiError ? e.detail : t("failed"), "error");
    }
  }

  async function replacePhoto() {
    setBusy(true);
    try {
      await api.del(`${path}/avatar`);
      await save({ enabled: true });
    } catch (e) {
      toast.push(e instanceof ApiError ? e.detail : t("failed"), "error");
    } finally {
      setBusy(false);
      setConfirm(false);
    }
  }

  // A runtime that predates mascots has nothing to offer.
  if (!options) return null;

  if (photo || look.enabled === false) {
    return (
      <div className="mascot-picker" data-testid="mascot-picker">
        <p className="mascot-help">{t(photo ? "photoOn" : "emojiOn")}</p>
        <button
          type="button"
          className="btn mascot-btn"
          disabled={busy}
          onClick={() => (photo ? setConfirm(true) : void save({ enabled: true }))}
        >
          {t("useMascot")}
        </button>
        {confirm && (
          <ConfirmModal
            title={t("confirmTitle")}
            message={t("confirmMsg")}
            confirmLabel={t("useMascot")}
            busy={busy}
            onConfirm={() => void replacePhoto()}
            onClose={() => setConfirm(false)}
          />
        )}
      </div>
    );
  }

  const tint = look.color || options.colors[0];
  const custom = !options.colors.includes(tint);

  return (
    <div className="mascot-picker" data-testid="mascot-picker">
      <div className="mascot-label">{t("shape")}</div>
      <div className="mascot-row" role="group" aria-label={t("shape")}>
        {options.shapes.map((s) => (
          <button
            key={s}
            type="button"
            className="mascot-shape"
            aria-pressed={look.shape === s}
            aria-label={t(`shape.${s}`)}
            title={t(`shape.${s}`)}
            onClick={() => void save({ shape: s })}
          >
            <img src={`/api/mascots/${s}?color=${tint.slice(1)}&v=${options.version}`} alt="" width={36} height={36} />
          </button>
        ))}
      </div>
      <div className="mascot-label">{t("color")}</div>
      <div className="mascot-row" role="group" aria-label={t("color")}>
        {options.colors.map((c) => (
          <button
            key={c}
            type="button"
            className="mascot-color"
            style={{ background: c }}
            aria-pressed={tint === c}
            aria-label={c}
            title={c}
            onClick={() => void save({ color: c })}
          />
        ))}
        <label
          className={`mascot-color is-custom${custom ? " is-on" : ""}`}
          style={custom ? { background: tint } : undefined}
          title={t("custom")}
        >
          <input
            type="color"
            aria-label={t("custom")}
            value={tint}
            onChange={(e) => {
              const next = e.target.value;
              window.clearTimeout(settle.current);
              settle.current = window.setTimeout(() => void save({ color: next }), 300);
            }}
          />
        </label>
      </div>
      <div className="mascot-row">
        <button
          type="button"
          className="btn mascot-btn"
          onClick={() =>
            void save({
              shape: pick(options.shapes, look.shape ?? undefined),
              color: pick(options.colors, tint),
            })
          }
        >
          <Shuffle size={13} strokeWidth={1.75} /> {t("shuffle")}
        </button>
        <button type="button" className="btn ghost mascot-btn" onClick={() => void save({ enabled: false })}>
          {t("useEmoji")}
        </button>
      </div>
      <p className="mascot-help">{t("help")}</p>
    </div>
  );
}
