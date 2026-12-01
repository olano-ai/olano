/**
 * "Before you start": shown once per deployment, after signing in and before
 * anything can be sent (src/consent.ts says why the stores ask for it). It
 * names no AI provider: the deployment's operator chooses the models, outside
 * the app. Declining leaves the person on this screen, with a way out.
 */

import { IonButton, IonContent, IonIcon, IonPage } from "@ionic/react";
import { shieldCheckmarkOutline } from "ionicons/icons";

import { APP_TERMS_URL, PRIVACY_URL, operatorOf } from "../../consent.ts";
import { demoOrigin } from "../../appConfig.ts";
import { appConfig } from "../../state/appConfig.ts";
import { agree } from "../../state/consent.ts";
import { hostOf, session, signOut, switchDeployment } from "../../state/session.ts";
import { useStore } from "../../state/store.ts";
import { openLink } from "../../ui/Markdown.tsx";

export function ConsentScreen() {
  const { origin, me } = useStore(session);
  const config = useStore(appConfig);
  if (!origin) return null;
  const host = hostOf(origin);
  const selfHosted = operatorOf(origin, demoOrigin(config.demo.url)) === "self-hosted";

  return (
    <IonPage>
      <IonContent className="ion-padding olano-start" fullscreen>
        <div className="olano-start-inner">
          <IonIcon icon={shieldCheckmarkOutline} className="olano-start-icon" color="primary" />
          <h1>Before you start</h1>
          <ul className="olano-consent-points">
            <li>
              What you send an agent (messages, files, photos and voice notes) goes to <strong>{host}</strong>, the deployment you
              connected to.
            </li>
            <li>
              Its agents answer with AI models chosen by whoever runs it. These may include <strong>third-party AI providers</strong>,
              which then process what you send.
            </li>
            {selfHosted && (
              <li>
                {host} is not run by Olano. Its operator, not Olano, decides which models it uses and how your data is handled.
              </li>
            )}
            <li>AI replies can be wrong. Check anything important before you rely on it.</li>
            <li>
              No objectionable or abusive content. To report a reply, press and hold it and choose Report: it goes to the deployment's
              administrators and to Olano.
            </li>
          </ul>
          <p className="olano-start-lead">
            By continuing you agree to the{" "}
            <a href="#" onClick={(e) => { e.preventDefault(); void openLink(APP_TERMS_URL); }}>
              App Terms of Use
            </a>{" "}
            and to sending your content to this deployment and its AI providers, as the{" "}
            <a href="#" onClick={(e) => { e.preventDefault(); void openLink(PRIVACY_URL); }}>
              Privacy Notice
            </a>{" "}
            describes.
          </p>
          <IonButton expand="block" className="olano-start-button" onClick={() => agree(origin)}>
            Agree and continue
          </IonButton>
          {me?.multi_user !== false && (
            <IonButton expand="block" fill="outline" onClick={() => void signOut()}>
              Sign out
            </IonButton>
          )}
          <IonButton fill="clear" expand="block" size="small" onClick={() => void switchDeployment()}>
            Use a different deployment
          </IonButton>
        </div>
      </IonContent>
    </IonPage>
  );
}
