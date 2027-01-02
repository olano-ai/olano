/**
 * The agent's mascot on its page: pick its shape and color, take a random one,
 * or show the emoji instead. Admins only, like every change to an agent.
 *
 * The shapes, the suggested colors and the drawings come from the deployment
 * (`GET /api/mascots`); one from before mascots answers 404 and the section is
 * not there. What is on now is read from the agent's avatar address
 * (agents/mascot.ts), so a change made in the dashboard shows here too.
 */

import { IonIcon, IonItem, IonLabel, IonList, useIonAlert, useIonToast } from "@ionic/react";
import { happyOutline, shuffleOutline } from "ionicons/icons";
import { useEffect, useRef, useState } from "react";

import { agentFace, mascotPath, shapeLabel, shuffled, type MascotLook } from "../../agents/mascot.ts";
import { haptic } from "../../native/haptics.ts";
import { messageOf } from "../../native/shell.ts";
import type { Agent } from "../../net/types.ts";
import { invalidate, useResource } from "../../state/resources.ts";
import { currentApi } from "../../state/session.ts";
import { displayName, loadImage } from "../../ui/Avatar.tsx";

/** One drawing. Keeps the last one up while the next loads, so a new color does not blink. */
function Drawing({ path }: { path: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void loadImage(path, { keep: false }).then((value) => alive && value && setSrc(value));
    return () => {
      alive = false;
    };
  }, [path]);
  return src ? <img src={src} alt="" width={40} height={40} /> : null;
}

export function MascotSection({ agent }: { agent: Agent }) {
  const [options] = useResource("mascots", () => currentApi().mascots());
  const face = agentFace(agent.avatar_url);
  const saved = face.kind === "mascot" ? face.look : null;
  // What was just tapped, shown at once; the saved look takes over when it arrives.
  const [tapped, setTapped] = useState<MascotLook | null>(null);
  const [busy, setBusy] = useState(false);
  const [alert] = useIonAlert();
  const [toast] = useIonToast();
  // A color input reports every step of a drag; only where it stops is saved.
  const settle = useRef<number | undefined>(undefined);

  // Saves on their way: an earlier one landing must not undo a later tap.
  const saving = useRef(0);

  useEffect(() => {
    if (!saving.current) setTapped(null);
  }, [agent.name, agent.avatar_url]);
  useEffect(() => () => window.clearTimeout(settle.current), []);

  const offer = options.data;
  if (!offer?.shapes?.length || !offer.colors?.length) return null;

  const problem = (error: unknown) =>
    void toast({ message: messageOf(error, "The mascot could not be changed."), duration: 4000, color: "danger" });

  async function save(patch: Partial<MascotLook> & { enabled?: boolean }) {
    const { url } = await currentApi().setMascot(agent.name, patch);
    // In hand before the roster names it, so the face swaps without a gap.
    if (url) await loadImage(url);
    invalidate("agents");
  }

  // Sends only what was tapped; the deployment keeps the rest of the look.
  async function wear(patch: Partial<MascotLook>) {
    window.clearTimeout(settle.current);
    const before = tapped ?? saved;
    if (before) setTapped({ ...before, ...patch });
    void haptic("light");
    saving.current += 1;
    try {
      await save(patch);
    } catch (error) {
      setTapped(null);
      problem(error);
    } finally {
      saving.current -= 1;
    }
  }

  async function change(work: () => Promise<void>) {
    window.clearTimeout(settle.current);
    setBusy(true);
    setTapped(null);
    try {
      await work();
      void haptic("light");
    } catch (error) {
      problem(error);
    } finally {
      setBusy(false);
    }
  }

  function useMascot() {
    if (face.kind !== "photo") {
      void change(() => save({ enabled: true }));
      return;
    }
    void alert({
      header: "Use a mascot instead?",
      message: `This removes ${displayName(agent)}'s photo. An admin can upload it again in the dashboard.`,
      buttons: [
        { text: "Cancel", role: "cancel" },
        {
          text: "Remove Photo",
          role: "destructive",
          handler: () =>
            void change(async () => {
              await currentApi().removeAvatar(agent.name);
              await save({ enabled: true });
            }),
        },
      ],
    });
  }

  const look = tapped ?? saved;
  if (!look) {
    return (
      <>
        <div className="olano-section">Mascot</div>
        <IonList inset>
          <IonItem button detail={false} lines="none" disabled={busy} onClick={useMascot}>
            <IonIcon slot="start" icon={happyOutline} color="primary" />
            <IonLabel color="primary">Use a Mascot</IonLabel>
          </IonItem>
        </IonList>
        <div className="olano-section-note">
          {face.kind === "photo"
            ? "This agent shows its photo. Using a mascot removes the photo."
            : "This agent shows its emoji, or its initial when it has none."}
        </div>
      </>
    );
  }

  const custom = !offer.colors.includes(look.color);
  return (
    <>
      <div className="olano-section">Mascot</div>
      <IonList inset className="olano-mascot">
        <IonItem lines="inset">
          <div className="olano-mascot-shapes" role="group" aria-label="Shape">
            {offer.shapes.map((shape) => (
              <button
                key={shape}
                type="button"
                className="olano-mascot-shape"
                aria-pressed={look.shape === shape}
                aria-label={shapeLabel(shape)}
                onClick={() => void wear({ shape })}
              >
                <Drawing path={mascotPath({ shape, color: look.color }, offer.version)} />
              </button>
            ))}
          </div>
        </IonItem>
        <IonItem lines="inset">
          <div className="olano-mascot-colors" role="group" aria-label="Color">
            {offer.colors.map((color) => (
              <button
                key={color}
                type="button"
                className="olano-mascot-color"
                aria-pressed={look.color === color}
                aria-label={`Color ${color}`}
                onClick={() => void wear({ color })}
              >
                <span style={{ background: color }} />
              </button>
            ))}
            <label className={`olano-mascot-color custom${custom ? " on" : ""}`}>
              <span style={custom ? { background: look.color } : undefined} />
              <input
                type="color"
                aria-label="Custom color"
                value={look.color}
                onChange={(e) => {
                  const color = e.target.value.toLowerCase();
                  window.clearTimeout(settle.current);
                  settle.current = window.setTimeout(() => void wear({ color }), 300);
                }}
              />
            </label>
          </div>
        </IonItem>
        <IonItem button detail={false} onClick={() => void wear(shuffled(offer, look))}>
          <IonIcon slot="start" icon={shuffleOutline} color="primary" />
          <IonLabel color="primary">Surprise Me</IonLabel>
        </IonItem>
        <IonItem button detail={false} lines="none" disabled={busy} onClick={() => void change(() => save({ enabled: false }))}>
          <IonIcon slot="start" icon={happyOutline} color="primary" />
          <IonLabel color="primary">Use the Emoji Instead</IonLabel>
        </IonItem>
      </IonList>
      <div className="olano-section-note">
        The face this agent wears everywhere when it has no photo. Pick a shape and a color, or your own color with the last circle. Changes save right away, for everyone.
      </div>
    </>
  );
}
