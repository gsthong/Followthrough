# Google Calendar automation setup

Implemented: Slack canonical task → existing Trello outbox + independent Google Calendar outbox → per-destination dashboard status. No ICS import in primary flow. Actual Google consent/event write remains unverified until owner configures Google OAuth.

## Owner setup (one-time)
1.Open https://console.cloud.google.com/ and select/create authorized project. Enable Google Calendar API. No paidresourcecreationneededforthisimplementation.
2.Google Auth Platform: configure consent screen, audience External in Testing; add your own test Google account. Request only calendar.events and calendar.calendars.readonly. Do not publish or bypass unverified app warnings for other users.
3.Create OAuth client: Web application. Authorized redirect URI EXACT `http://127.0.0.1:3100/calendar-callback` for local test. CloudredirectneedsactualupdatedHTTPSdeployment; do not invent callbackrouteonoldcloudrelease.
4.Google Calendar Settings: create a separate calendar `FOLLOWTHROUGH Test`. Integrate calendar → Calendar ID. Not `primary`. Existing ledger supports IDs<=120characters; longer IDs require schema change first.
5.Store GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI, GOOGLE_CALENDAR_ID in ignored.env, not chat/Git. Recreate api+automation to load env. Dedicated0600tokenfilesinprivateDocker volume, notDBconfig/browser.
6.Open private Slack pilot workspace in Control Center (operator gives a private session, never rootAPP_SECRET). Integrations → Connect Google Calendar → explicitconsent → signintoauthorizedtestGoogleaccount → Allow → callback. Publicdemo cannotattachglobalGooglecredentials.
7.Automation detects dated canonical tasks and queues versioned Calendar writes. Poll per-destination status in /workflow. Verify actual event sameUUIDderivedID and nextversionupdatesameevent.

## Safety/semantics
Date-onlydeadline→all-dayevent. No guests, invitations, reminders, location or guessedmeetingtime. Completedtaskstateinmanagedeventtext; cancelledstatus cancelsevent. ExternalhumaneditswithchangedETagneedreview; no blind overwrite. Unknownwriteoutcome becomes reconciliation, no duplicatePOSTretry. Due removedaftereventexists needsreview notsilentlystale success. Calendar is outbounddeadlineprojection, not bidirectionalmeetingeditor; TrelloDone remainsauthorizedcanonicalcompletioninput.

## Remaining honest gates
Googleclientconfiguration, actualconsent/refreshtoken, eventcreation/update/deletion andremoteconflictacceptance still require liveproviderchecks. FakeHTTP/DB/UItests donotprove liveGoogleinstallation. Slack/Trellopilotalreadyreal; Calendarcurrentlysetup_requireduntilabovecompleted.
