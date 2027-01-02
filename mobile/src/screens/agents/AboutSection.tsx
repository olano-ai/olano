/**
 * Who an agent is, on its page: its name, handle, description and system
 * prompt. Everyone who can open the agent reads them; whoever may configure it
 * (`canEditAgent`, the dashboard's rule) gets Edit.
 */

import {
  IonButton,
  IonButtons,
  IonContent,
  IonHeader,
  IonInput,
  IonItem,
  IonLabel,
  IonList,
  IonModal,
  IonNote,
  IonSpinner,
  IonTextarea,
  IonTitle,
  IonToolbar,
  useIonActionSheet,
  useIonToast,
} from "@ionic/react";
import { useEffect, useRef, useState } from "react";

import { canEditAgent, changesIn, draftOf, type AgentDraft } from "../../agents/details.ts";
import { haptic } from "../../native/haptics.ts";
import { messageOf } from "../../native/shell.ts";
import type { AgentDetail } from "../../net/types.ts";
import { invalidate, useResource } from "../../state/resources.ts";
import { currentApi, session } from "../../state/session.ts";
import { useStore } from "../../state/store.ts";
import { displayName } from "../../ui/Avatar.tsx";
import { ErrorNote } from "../../ui/Empty.tsx";

export function useAgentDetail(name: string) {
  return useResource<AgentDetail>(name ? `agent-detail:${name}` : null, () => currentApi().agentDetail(name));
}

export function AboutSection({ name }: { name: string }) {
  const [resource, reload] = useAgentDetail(name);
  const canEdit = canEditAgent(useStore(session).me);
  const [reading, setReading] = useState(false);
  const [editing, setEditing] = useState(false);
  const detail = resource.data;

  if (!detail) {
    return resource.error ? (
      <ErrorNote message={resource.error} onRetry={() => void reload()} />
    ) : (
      <div className="olano-about-loading">
        <IonSpinner name="crescent" />
      </div>
    );
  }

  const description = (detail.description ?? "").trim();
  const prompt = (detail.system_prompt ?? "").trim();
  return (
    <>
      <div className="olano-section olano-about-head">
        About
        {canEdit && (
          <IonButton fill="clear" size="small" aria-label="Edit name, description and system prompt" onClick={() => setEditing(true)}>
            Edit
          </IonButton>
        )}
      </div>
      <IonList inset className="olano-about">
        <IonItem>
          <IonLabel className="ion-text-wrap">
            <p>Name</p>
            <h3>{displayName(detail)}</h3>
          </IonLabel>
        </IonItem>
        <IonItem>
          <IonLabel className="ion-text-wrap">
            <p>Handle</p>
            <h3>{detail.name}</h3>
          </IonLabel>
        </IonItem>
        <IonItem>
          <IonLabel className="ion-text-wrap">
            <p>Description</p>
            <h3 className={description ? "" : "none"}>{description || "No description yet"}</h3>
          </IonLabel>
        </IonItem>
        <IonItem lines="none" button={!!prompt} detail={!!prompt} onClick={prompt ? () => setReading(true) : undefined}>
          <IonLabel className="ion-text-wrap">
            <p>System Prompt</p>
            <h3 className={prompt ? "olano-prompt-preview" : "none"}>{prompt || "No system prompt yet"}</h3>
          </IonLabel>
        </IonItem>
      </IonList>
      {!canEdit && <IonNote className="olano-list-note">Only an admin of this deployment can change these.</IonNote>}

      <IonModal isOpen={reading} onDidDismiss={() => setReading(false)}>
        <IonHeader>
          <IonToolbar>
            <IonTitle>System Prompt</IonTitle>
            <IonButtons slot="end">
              <IonButton strong onClick={() => setReading(false)}>
                Done
              </IonButton>
            </IonButtons>
          </IonToolbar>
        </IonHeader>
        <IonContent>
          <div className="olano-prompt-text">{prompt}</div>
        </IonContent>
      </IonModal>
      {canEdit && <AgentEditor open={editing} detail={detail} onClose={() => setEditing(false)} />}
    </>
  );
}

function AgentEditor({ open, detail, onClose }: { open: boolean; detail: AgentDetail; onClose: () => void }) {
  const [opened, setOpened] = useState<AgentDraft>(() => draftOf(detail));
  const [draft, setDraft] = useState<AgentDraft>(opened);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sheet] = useIonActionSheet();
  const [toast] = useIonToast();
  const wasOpen = useRef(false);

  // Seeded once per opening: a refresh arriving mid-edit must not replace what is being typed.
  useEffect(() => {
    if (open && !wasOpen.current) {
      const fresh = draftOf(detail);
      setOpened(fresh);
      setDraft(fresh);
      setBusy(false);
      setError(null);
    }
    wasOpen.current = open;
  }, [open, detail]);

  const changes = changesIn(opened, draft);
  const set = (patch: Partial<AgentDraft>) => setDraft((d) => ({ ...d, ...patch }));

  function cancel() {
    if (!changes) return onClose();
    void sheet({
      header: "Discard your changes?",
      buttons: [
        { text: "Discard Changes", role: "destructive" },
        { text: "Keep Editing", role: "cancel" },
      ],
      // The editor closes once the sheet is gone: closed under it, Ionic leaves the page behind hidden from screen readers.
      onDidDismiss: (e) => {
        if (e.detail.role === "destructive") onClose();
      },
    });
  }

  async function save() {
    if (!changes || busy) return;
    setBusy(true);
    setError(null);
    try {
      await currentApi().updateAgent(detail.name, changes);
      void haptic("success");
      invalidate("agent-detail:");
      invalidate("agents");
      onClose();
      void toast({ message: "Saved.", duration: 2000 });
    } catch (e) {
      setBusy(false);
      setError(messageOf(e, "The changes could not be saved."));
    }
  }

  return (
    // Android's Back button closes a modal by its "backdrop" role: with changes unsaved only the buttons do.
    <IonModal isOpen={open} onDidDismiss={onClose} canDismiss={async (_data, role) => role !== "backdrop" || !changes}>
      <IonHeader>
        <IonToolbar>
          <IonButtons slot="start">
            <IonButton disabled={busy} onClick={cancel}>
              Cancel
            </IonButton>
          </IonButtons>
          <IonTitle>Edit Agent</IonTitle>
          <IonButtons slot="end">
            <IonButton strong disabled={!changes || busy} onClick={() => void save()}>
              {busy ? <IonSpinner name="crescent" /> : "Save"}
            </IonButton>
          </IonButtons>
        </IonToolbar>
      </IonHeader>
      <IonContent className="olano-grouped">
        {error && (
          <IonNote className="olano-list-note error olano-edit-error" role="alert">
            {error}
          </IonNote>
        )}
        <IonList inset>
          <IonItem lines="none">
            <IonInput
              label="Name"
              labelPlacement="stacked"
              placeholder={detail.name}
              value={draft.display_name}
              autocapitalize="words"
              onIonInput={(e) => set({ display_name: String(e.detail.value ?? "") })}
            />
          </IonItem>
        </IonList>
        <IonNote className="olano-list-note">
          What the agent is called, for example "Merli the Analyst". Leave it empty to use its handle, {detail.name}, which never
          changes.
        </IonNote>
        <IonList inset>
          <IonItem lines="none">
            <IonTextarea
              label="Description"
              labelPlacement="stacked"
              placeholder="Handles invoices and billing questions."
              autoGrow
              rows={2}
              value={draft.description}
              autocapitalize="sentences"
              onIonInput={(e) => set({ description: String(e.detail.value ?? "") })}
            />
          </IonItem>
        </IonList>
        <IonNote className="olano-list-note">
          One line saying what the agent is for. Other agents read it when deciding who to hand a task to.
        </IonNote>
        <IonList inset>
          <IonItem lines="none">
            <IonTextarea
              label="System Prompt"
              labelPlacement="stacked"
              placeholder="You are a helpful AI assistant…"
              autoGrow
              rows={8}
              value={draft.system_prompt}
              autocapitalize="sentences"
              onIonInput={(e) => set({ system_prompt: String(e.detail.value ?? "") })}
            />
          </IonItem>
        </IonList>
        <IonNote className="olano-list-note">
          The instructions the agent reads at the start of every turn: its role, tone, rules and priorities. Its workspace files are
          added to this automatically. A running agent picks up a change within a few seconds.
        </IonNote>
      </IonContent>
    </IonModal>
  );
}
