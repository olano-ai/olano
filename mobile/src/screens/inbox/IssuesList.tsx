/**
 * The Inbox's Issues: every issue on the deployment's tracker, not only the
 * ones an alert pointed at. The open ones by default, the closed ones or all
 * of them, held by anyone or by the people and agents picked (AssigneeSheet);
 * tap one to read it, comment, hand it to an agent or close it (IssuePage).
 */

import { IonChip, IonIcon, IonItem, IonLabel, IonList, IonNote, IonSkeletonText } from "@ionic/react";
import { checkmarkCircleOutline, chevronDown } from "ionicons/icons";
import { useState } from "react";

import {
  ISSUE_STATUSES,
  assigneeLabel,
  bareName,
  issueListKey,
  mergeIssues,
  myPrincipal,
  principalKind,
  type IssueFilter,
  type IssueStatus,
} from "../../inbox/issues.ts";
import type { Issue, IssuePeople } from "../../net/types.ts";
import { useResource } from "../../state/resources.ts";
import { currentApi, session } from "../../state/session.ts";
import { useStore } from "../../state/store.ts";
import { displayName } from "../../ui/Avatar.tsx";
import { Empty, ErrorNote } from "../../ui/Empty.tsx";
import { ago } from "../../ui/time.ts";
import { useAgents } from "../chats/AgentsPage.tsx";
import { AssigneeSheet } from "./AssigneeSheet.tsx";

const LABELS: Record<IssueStatus, string> = { open: "Open", closed: "Closed", all: "All" };

const EMPTY: Record<IssueStatus, { title: string; body: string }> = {
  open: { title: "No open issues", body: "When an agent or a person files an issue, it shows up here." },
  closed: { title: "No closed issues", body: "An issue moves here when you or an agent closes it." },
  all: { title: "No issues yet", body: "Agents and people file issues to track work; they show up here." },
};

/** With people picked, an empty list says nothing about everyone else's issues. */
const PICKED_BODY = "Nobody you picked under Assigned to has one. Pick Everyone to see them all.";
const EMPTY_PICKED: Record<IssueStatus, { title: string; body: string }> = {
  open: { title: "No open issues", body: PICKED_BODY },
  closed: { title: "No closed issues", body: PICKED_BODY },
  all: { title: "No issues", body: PICKED_BODY },
};

export function useIssues(filter: IssueFilter) {
  return useResource<Issue[]>(
    issueListKey(filter),
    async () => {
      const api = currentApi();
      // The tracker filters by one assignee, so several are one request each.
      const lists = await Promise.all((filter.assignees.length ? filter.assignees : [""]).map((who) => api.issues(filter.status, who)));
      return mergeIssues(lists.map((l) => l.issues ?? []));
    },
    30000,
  );
}

export function IssuesList() {
  const [status, setStatus] = useState<IssueStatus>("open");
  const [assignees, setAssignees] = useState<string[]>([]);
  const [picking, setPicking] = useState(false);
  const [issues, reload] = useIssues({ status, assignees });
  const [people, reloadPeople] = useResource<IssuePeople>("issues:people", () => currentApi().issuePeople(), 300000);
  const [agents] = useAgents();
  const me = myPrincipal(useStore(session).me);

  const name = (principal: string) => {
    if (!principal) return "Unassigned";
    if (principal === me) return "You";
    if (principalKind(principal) === "agent") {
      const agent = agents.data?.find((a) => a.name === bareName(principal));
      if (agent) return displayName(agent);
    }
    return people.data?.display_names?.[principal] || bareName(principal);
  };

  return (
    <>
      <div className="olano-filters">
        <div className="olano-chips" role="group" aria-label="Show issues">
          {ISSUE_STATUSES.map((id) => (
            <IonChip
              key={id}
              outline={status !== id}
              color={status === id ? "primary" : undefined}
              aria-pressed={status === id}
              onClick={() => setStatus(id)}
            >
              <IonLabel>{LABELS[id]}</IonLabel>
            </IonChip>
          ))}
          <IonChip
            className="olano-assignee-chip"
            outline={!assignees.length}
            color={assignees.length ? "primary" : undefined}
            aria-haspopup="dialog"
            onClick={() => setPicking(true)}
          >
            <IonLabel>{assigneeLabel(assignees, (who) => (who === me ? "you" : name(who)))}</IonLabel>
            <IonIcon icon={chevronDown} aria-hidden="true" />
          </IonChip>
        </div>
      </div>

      {issues.error && !issues.data && <ErrorNote message={issues.error} onRetry={() => void reload()} />}

      {!issues.data && !issues.error && (
        <IonList inset>
          {[0, 1, 2].map((i) => (
            <IonItem key={i}>
              <IonLabel>
                <IonSkeletonText animated style={{ width: "65%" }} />
                <IonSkeletonText animated style={{ width: "40%" }} />
              </IonLabel>
            </IonItem>
          ))}
        </IonList>
      )}

      {issues.data && issues.data.length === 0 && <Empty icon={checkmarkCircleOutline} {...(assignees.length ? EMPTY_PICKED[status] : EMPTY[status])} />}

      {issues.data && issues.data.length > 0 && (
        <IonList inset>
          {issues.data.map((issue) => (
            <IonItem key={issue.id} button detail routerLink={`/inbox/issues/${issue.id}`} className={issue.state === "closed" ? "olano-read" : undefined}>
              <IonLabel className="ion-text-wrap">
                <h3>
                  <span className="olano-issue-number">#{issue.id}</span> {issue.title}
                </h3>
                <p className="olano-issue-row-meta">
                  {issue.state === "closed" && <span className="olano-issue-closed">Closed</span>}
                  <span className="olano-issue-type-tag">{issue.type}</span>
                  {name(issue.assignee)}
                  {issue.comment_count ? ` · ${issue.comment_count} ${issue.comment_count === 1 ? "comment" : "comments"}` : ""}
                </p>
              </IonLabel>
              <IonNote slot="end" className="olano-row-time">
                {ago(issue.updated_at)}
              </IonNote>
            </IonItem>
          ))}
        </IonList>
      )}

      <AssigneeSheet
        open={picking}
        onClose={() => setPicking(false)}
        people={people}
        onRetry={reloadPeople}
        agents={agents.data ?? []}
        me={me}
        name={name}
        picked={assignees}
        onChange={setAssignees}
      />
    </>
  );
}
