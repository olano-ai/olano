/**
 * Whose issues the Issues list shows: everyone's, or those of the people and
 * agents ticked here. Each tick applies at once to the list behind the sheet.
 */

import {
  IonButton,
  IonButtons,
  IonContent,
  IonHeader,
  IonIcon,
  IonItem,
  IonLabel,
  IonList,
  IonModal,
  IonSpinner,
  IonTitle,
  IonToolbar,
} from "@ionic/react";
import { checkmark, peopleOutline, personOutline } from "ionicons/icons";

import { bareName } from "../../inbox/issues.ts";
import { haptic } from "../../native/haptics.ts";
import type { Agent, IssuePeople } from "../../net/types.ts";
import type { Resource } from "../../state/store.ts";
import { Avatar } from "../../ui/Avatar.tsx";
import { ErrorNote } from "../../ui/Empty.tsx";

export function AssigneeSheet({
  open,
  onClose,
  people,
  onRetry,
  agents,
  me,
  name,
  picked,
  onChange,
}: {
  open: boolean;
  onClose: () => void;
  people: Resource<IssuePeople>;
  onRetry: () => Promise<void>;
  agents: Agent[];
  me: string;
  name: (principal: string) => string;
  picked: string[];
  onChange: (picked: string[]) => void;
}) {
  const byName = (a: string, b: string) => name(a).localeCompare(name(b));
  const humans = [me, ...(people.data?.humans ?? []).filter((h) => h !== me).sort(byName)];
  const bots = [...(people.data?.agents ?? [])].sort(byName);

  function toggle(principal: string) {
    void haptic("light");
    onChange(picked.includes(principal) ? picked.filter((p) => p !== principal) : [...picked, principal]);
  }

  const row = (principal: string) => {
    const agent = agents.find((a) => principal === `ai-${a.name}`);
    return (
      <PickRow key={principal} label={name(principal)} on={picked.includes(principal)} onClick={() => toggle(principal)}>
        {agent ? (
          <Avatar agent={agent} size={32} />
        ) : principal.startsWith("ai-") ? (
          <Avatar agent={{ name: bareName(principal) }} size={32} />
        ) : (
          <IonIcon icon={personOutline} aria-hidden="true" />
        )}
      </PickRow>
    );
  };

  return (
    <IonModal isOpen={open} onDidDismiss={onClose} breakpoints={[0, 0.65, 1]} initialBreakpoint={0.65} className="olano-assignee-sheet">
      <IonHeader>
        <IonToolbar>
          <IonTitle>Assigned To</IonTitle>
          <IonButtons slot="end">
            <IonButton strong onClick={onClose}>
              Done
            </IonButton>
          </IonButtons>
        </IonToolbar>
      </IonHeader>
      <IonContent className="olano-grouped">
        <IonList inset>
          <PickRow
            label="Everyone"
            hint="Unassigned issues too"
            on={!picked.length}
            onClick={() => {
              void haptic("light");
              onChange([]);
            }}
          >
            <IonIcon icon={peopleOutline} aria-hidden="true" />
          </PickRow>
        </IonList>
        <div className="olano-section">People</div>
        <IonList inset>{humans.map(row)}</IonList>
        {bots.length > 0 && (
          <>
            <div className="olano-section">Agents</div>
            <IonList inset>{bots.map(row)}</IonList>
          </>
        )}
        {!people.data &&
          (people.error ? (
            <ErrorNote message={people.error} onRetry={() => void onRetry()} />
          ) : (
            <div className="olano-empty">
              <IonSpinner name="crescent" />
            </div>
          ))}
      </IonContent>
    </IonModal>
  );
}

function PickRow({
  label,
  hint,
  on,
  onClick,
  children,
}: {
  label: string;
  hint?: string;
  on: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <IonItem button detail={false} onClick={onClick} aria-pressed={on} className="olano-pick-row">
      <div slot="start" className="olano-assignee-picture">
        {children}
      </div>
      <IonLabel>
        <h3>{label}</h3>
        {hint && <p>{hint}</p>}
      </IonLabel>
      <span slot="end" className={on ? "olano-pick-mark on" : "olano-pick-mark"} aria-hidden="true">
        {on && <IonIcon icon={checkmark} />}
      </span>
    </IonItem>
  );
}
