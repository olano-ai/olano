# First release: what only the owner can do

The ordered steps for Olano 1.0 on the App Store and Google Play that need a
person: accounts, keys, consoles, a phone. Everything that could live in the
repositories already does (the app, the consent screen, reporting, the store
copy, the build workflows, the olano.ai pages). `SUBMISSION.md` is the full
checklist; this file is the same journey in order, with the exact pages.

Where a step stores a secret, keep the original file and its passwords in the
team's password manager. Never paste one into a chat, an issue or a commit.

Rough timing: Apple's organization enrollment can take one to two weeks
(D-U-N-S), Google's a few days. Start A, B, C1 and D1 on day one.

---

## A. Merge, deploy, check (about 30 minutes)

1. **Cloud repository.** Open the pull request for branch
   `claude/ecstatic-franklin-0cjvfq` in `olano-ai/cloud`, read it, merge it.
   It adds the olano.ai pages (`/app-terms`, `/support`, `/account-deletion`,
   the app section of `/privacy.html`), the report endpoint and migration
   `0112_mobile_content_reports` (applied by the deploy's migrate job).
   https://github.com/olano-ai/cloud/pulls
2. **Read the legal pages once they are live**, and have whoever owns legal
   matters read them too. Commitments they make on Olano's behalf:
   - https://olano.ai/app-terms: reports about deployments Olano runs are
     acted on **within 24 hours** (Apple expects a prompt response for apps
     with user-generated content); Singapore law.
   - https://olano.ai/account-deletion: Olano Cloud account deletion is
     completed **within 30 days**, and invoices and payment records are kept.
   - https://olano.ai/privacy.html, section "The Olano app".
   If any of it is wrong, change the page in the cloud repository
   (`apps/web/public/`) before submitting.
3. **Check from any terminal** that everything answers:
   ```
   for u in https://olano.ai/app-terms https://olano.ai/support https://olano.ai/account-deletion https://olano.ai/privacy.html; do curl -s -o /dev/null -w "%{http_code} $u\n" "$u"; done
   curl -si -X OPTIONS https://cloud.olano.ai/api/v1/mobile/reports | head -1
   ```
   Expect `200` four times, then `HTTP/2 204`.
4. **Report emails.** Reports are always stored in the cloud database (table
   `mobile_content_reports`), and an email goes to support@olano.ai. That
   email only arrives if the olano.ai domain is verified in Resend:
   https://resend.com/domains (look for olano.ai with status *Verified*). To
   see stored reports without email: Supabase, Table editor,
   `mobile_content_reports`.
5. **Olano repository.** Merge the pull request for the same branch in
   `olano-ai/olano`: https://github.com/olano-ai/olano/pulls. The two build
   workflows can only be started from the Actions tab once they are on `main`.

## B. The demo deployment (the review depends on it)

Today `demo.olano.run` does not exist, while every installed app offers
**Try the demo**. Apple and Google reviewers use it to get in; without it the
app is rejected. Full procedure: `DEMO.md`, sections 1 and 2. In short:

1. https://cloud.olano.ai: sign in with an Olano-owned organization (not a
   customer's) and create a managed deployment named `demo`, so its address is
   `https://demo.olano.run`. Smallest size that runs three agents.
2. Open https://demo.olano.run and finish first-run setup with a team-owned
   **admin** account (for example `mobile-demo@olano.ai`). Never hand it out.
3. Create three agents from the catalog (a research analyst, a writer, a
   scheduler) with names, avatars, a description and one example
   conversation each. Put them on an inexpensive model.
4. Users: add `demo@olano.run`, name "Demo", role **Member** (never Admin), a
   long random password (password manager, entry "Olano demo template"). Grant
   it the three agents.
5. Hardening from `DEMO.md` section 2: a monthly credit cap with alerts at 50 %
   and 80 %, no connectors, MCP servers, messengers, email, webhooks or
   external access, browser control off.
6. Founder console, the deployment, **Settings**, Overrides JSON:
   `{"extensions": {"demo_account": "demo@olano.run"}}`, save. It takes effect
   on the box's next settings poll (about 15 minutes).
7. Check:
   ```
   curl -si -X POST https://demo.olano.run/api/auth/demo | head -5
   ```
   Expect `200` and a `Set-Cookie` line.
8. On your phone: Settings, Switch deployment, **Try the demo**, then
   **Agree and continue**: you land on the demo's agents.

Until step 7 passes you can hide the button by setting
`MOBILE_DEMO_ENABLED=false` on the cloud web app (`.do/app-cloud.yaml` in the
cloud repository, then the Deploy cloud workflow). Turn it back on before
submitting.

## C. Apple

### C1. Developer Program for the company (once; can take 1 to 2 weeks)

1. Get or look up the company's D-U-N-S number:
   https://developer.apple.com/enroll/duns-lookup/
2. Enroll as an **Organization** (seller shown as Olano, not a person),
   USD 99 a year: https://developer.apple.com/programs/enroll/
3. When approved, note the **Team ID**: https://developer.apple.com/account,
   Membership details.

### C2. Identifiers (once)

https://developer.apple.com/account/resources/identifiers/list

1. "+", **App Groups**, identifier `group.ai.olano.app`.
2. "+", **App IDs**, App, Bundle ID (explicit) `ai.olano.app`, description
   "Olano". Capabilities: **Push Notifications** and **App Groups** (then
   *Configure*, tick `group.ai.olano.app`).
3. The same for `ai.olano.app.share` (description "Olano Share") and
   `ai.olano.app.widgets` ("Olano Widgets"), each with **App Groups** only.

(Automatic signing would create these on the first build, but doing it by hand
avoids a failed first run.)

### C3. Push key for the cloud relay (once)

1. https://developer.apple.com/account/resources/authkeys/add: name "Olano
   APNs", tick **Apple Push Notifications service (APNs)**, environment
   *Sandbox & Production*, Continue, Register, **Download** the
   `AuthKey_XXXXXXXXXX.p8` (Apple lets you download it once). Note the Key ID.
2. https://github.com/olano-ai/cloud/settings/secrets/actions, *New repository
   secret*, three times:
   - `OLANO_APNS_KEY_P8`: the output of `base64 -i AuthKey_XXXXXXXXXX.p8 | tr -d '\n'`
   - `OLANO_APNS_KEY_ID`: the Key ID
   - `OLANO_APNS_TEAM_ID`: the Team ID
3. Redeploy so the relay picks them up:
   https://github.com/olano-ai/cloud/actions/workflows/deploy-cloud.yml, *Run
   workflow* on `main`.

### C4. App Store Connect API key for the TestFlight workflow (once)

1. https://appstoreconnect.apple.com/access/integrations/api, *Team Keys*,
   "+", name "GitHub TestFlight", access **Admin**, Generate. **Download** the
   `.p8` (once only). Note the **Key ID** and the **Issuer ID** shown above
   the list.
2. https://github.com/olano-ai/olano/settings/secrets/actions, four secrets:
   - `APPLE_TEAM_ID`: the Team ID
   - `ASC_KEY_ID`: the Key ID
   - `ASC_ISSUER_ID`: the Issuer ID
   - `ASC_KEY_P8_BASE64`: the output of `base64 -i AuthKey_XXXXXXXXXX.p8 | tr -d '\n'`

### C5. The app record (once)

https://appstoreconnect.apple.com/apps, "+", *New App*:
platform **iOS**, name **Olano**, primary language English (U.S.), bundle ID
`ai.olano.app`, SKU `olano-ios`, user access Full Access.

Then, in the app:
- **App Information**: subtitle and categories from `LISTING.md`; Content
  Rights: **Yes**, it shows third-party content (replies can quote web pages;
  `COMPLIANCE.md` says why); **Age Rating**, answer
  exactly as `COMPLIANCE.md`; License Agreement left at Apple's standard EULA.
- **App Privacy**: privacy policy URL `https://olano.ai/privacy.html`, then
  the data types exactly as `PRIVACY.md`, and *Publish*.
- **Pricing and Availability**: Free; countries where Olano is offered
  (leave China out).

### C6. Build and TestFlight

1. https://github.com/olano-ai/olano/actions/workflows/mobile-testflight.yml,
   *Run workflow*, branch `main`. About 20 minutes; then Apple processes the
   build for 10 to 30 minutes and emails you.
2. If it fails, open the run, download the `testflight-logs` artifact and send
   me the error.
3. https://appstoreconnect.apple.com/apps, Olano, **TestFlight**, *Internal
   Testing*, "+", add yourself and the team. Install with the TestFlight app
   on your iPhone (App Store: "TestFlight").
4. On the iPhone, from a fresh install, check: connect to a real deployment,
   *Before you start* shows, Agree, chat, a photo, a voice note, turn on
   notifications in Settings and get one, press and hold a reply and Report
   it (check it reached `mobile_content_reports` or support@olano.ai), Sign
   out, Switch deployment, Try the demo. Also rotate to landscape and try an
   iPad if you have one.

### C7. Screenshots (a Mac with Xcode)

Required: iPhone 6.9" (1320 x 2868) and, because the app runs on iPad, iPad
13" (2064 x 2752). Shot list and captions: `SCREENSHOTS.md`. On a Mac:
```
cd mobile && npm ci && npm run sync:ios && npx cap run ios   # pick "iPhone 17 Pro Max"
xcrun simctl status_bar booted override --time 9:41 --batteryLevel 100 --cellularBars 4
xcrun simctl io booted screenshot 01-conversation.png
```
Take them on the demo deployment so nothing real appears. Repeat with the iPad
Pro 13-inch simulator.

### C8. Submit

https://appstoreconnect.apple.com/apps, Olano, the 1.0 version page:
1. Screenshots, promotional text, description, keywords, support URL
   `https://olano.ai/support`, marketing URL `https://olano.ai`, What's New:
   all from `LISTING.md`.
2. **Build**: the TestFlight build you tested.
3. **App Review Information**: your contact details; tick *Sign-in required*,
   user `demo@olano.run`, password from the password manager; **Notes**: the
   "App Store review notes" block in `REVIEW_NOTES.md`, with the password
   filled in.
4. Version Release: **Manually release this version**.
5. *Add for Review*, *Submit*. While in review keep the demo up and do not
   change `MOBILE_DEMO_*` on the cloud.

## D. Google Play

### D1. Play Console for the company (once; a few days)

https://play.google.com/console/signup: choose **Organization**, D-U-N-S
number, USD 25 once. An organization account skips the 12-tester, 14-day
closed test that personal accounts need.

### D2. Firebase, for Android notifications (once)

1. https://console.firebase.google.com, *Create a project* named "Olano"
   (Analytics off is fine).
2. In the project, *Add app*, Android, package name `ai.olano.app`, Register,
   **download `google-services.json`**. Skip the remaining SDK steps (the app
   already has them).
3. For the cloud relay: gear icon, *Project settings*, **Service accounts**,
   *Generate new private key*, which downloads a JSON file.
4. https://github.com/olano-ai/cloud/settings/secrets/actions, secret
   `OLANO_FCM_SERVICE_ACCOUNT_JSON`: the output of
   `base64 -i <that file>.json | tr -d '\n'`. Then run
   https://github.com/olano-ai/cloud/actions/workflows/deploy-cloud.yml again.

### D3. The upload key (once)

On your computer, outside any repository (Java must be installed):
```
keytool -genkeypair -v -keystore olano-upload.jks -keyalg RSA -keysize 4096 -validity 10000 -alias upload
```
Choose a store password and a key password; put the `.jks` file and both
passwords in the password manager. Losing them is recoverable (Play lets you
reset an upload key) but slow.

### D4. Secrets for the build workflow (once)

https://github.com/olano-ai/olano/settings/secrets/actions, five secrets:
- `ANDROID_UPLOAD_KEYSTORE_BASE64`: `base64 -i olano-upload.jks | tr -d '\n'`
- `ANDROID_UPLOAD_STORE_PASSWORD`: the store password
- `ANDROID_UPLOAD_KEY_ALIAS`: `upload`
- `ANDROID_UPLOAD_KEY_PASSWORD`: the key password
- `ANDROID_GOOGLE_SERVICES_JSON_BASE64`: `base64 -i google-services.json | tr -d '\n'`

### D5. Build

https://github.com/olano-ai/olano/actions/workflows/mobile-play.yml, *Run
workflow*, `main`. About 10 minutes. Download the `olano-android-release-aab`
artifact from the run's page and unzip it: `olano-1.0.0-<code>.aab`.

### D6. The app in Play Console

https://play.google.com/console, *Create app*: name **Olano**, English
(United States), App, Free, accept the declarations. Then, from the
dashboard's *Set up your app* list:
- **App content**: privacy policy `https://olano.ai/privacy.html`; **App
  access**, exactly as the Google Play block in `REVIEW_NOTES.md`; Ads: No;
  content rating questionnaire as `COMPLIANCE.md`; target audience 18 and
  over; news, government, financial, health: No; **Data safety** exactly as
  `PRIVACY.md`, with the deletion URL `https://olano.ai/account-deletion`;
  advertising ID: No.
- **Main store listing**: short and full description from `LISTING.md`, the
  icon `mobile/store/graphics/play-icon-512.png`, the feature graphic
  `mobile/store/graphics/play-feature-1024x500.png`, 2 to 8 phone
  screenshots (an Android emulator in Android Studio, Pixel 9 Pro:
  `adb exec-out screencap -p > 01.png`).
- **Store settings**: category Productivity, email support@olano.ai, website
  https://olano.ai.

### D7. Internal test, then production

1. *Testing*, **Internal testing**, *Create new release*. On the first
   upload Play asks about app signing: accept **Play App Signing**. Upload the
   `.aab`, release name `1.0.0`, notes from `LISTING.md`, save, roll out.
2. *Testers*: create an email list with your Google account, copy the opt-in
   link, open it on an Android phone, install, run the same checks as C6
   step 4.
3. Read the *Pre-launch report* when it appears and fix anything it flags.
4. *Production*, *Create new release*, *Add from library* (the tested
   bundle), countries, staged rollout 20 %, *Send for review*.

## E. After approval

1. Apple: *Release This Version*. Google: raise the rollout to 100 %.
2. Keep the demo running: every future update is reviewed with it again.
3. Note in the release ticket where the screenshots, the upload key, the APNs
   and API keys and the demo template password live.
4. Every later release: bump `version` in `mobile/package.json`,
   `versionName` in `mobile/android/app/build.gradle` and `MARKETING_VERSION`
   in the Xcode project together (`npm test` checks), then run the two
   workflows again. If the App Terms change significantly, bump
   `TERMS_VERSION` in `mobile/src/consent.ts` so everyone agrees again.
