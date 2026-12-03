# Final submission review —2026-12-03

**Closure status (2026-12-03 18:30 Asia/Ho_Chi_Minh):** PR #16 was merged into
`followthrough` at `69a21cf`; `master` was fast-forwarded and pushed; no PR remains
open. Documentation/evidence follow-ups remain after the merge. The
public deployment runs release `a84498d`; later feature checkpoint `45e1a40`
(per-person `.ics`, HR review queue) is merged and CI-green but **not deployed**. The
verified showcase loop and its limits are recorded in `PROJECT_STATE.md` and `DEMO.md`.

## Source integration
Fetched and preserved contributor stack PR11→12→13→14, latest066d4f5, via fast-forward onto integration/submission-final. PRs remain OPEN at audit; no claim previouslymerged. UI changes kept; no redesign/rewrite. User authorized pull/merge after verification. Existingbefore/master recovery unchanged.

## Actual reproduced defects / repairs
1. CIcanonical-backend red from four429invite tests; globalGuardhistory reset per isolatedtest, not productionquota reduction.
2. Transcript overlap dedup same-title differentowner/deadline lost assignment; regression failed old code, fixed assignmentidentity.
3. Chunkbudget silently omitted transcript tail; explicitTRANSCRIPT_CHUNK_LIMITbeforeprovider, workerterminalfailed no paidretry.
4. Worker lease>=210s for180schunkbudget; prevents overlappingreclaims during legitimate multi-chunkextraction.
5. SlackdurableproposalactionnowACKbeforebest-effortmessageUIupdate; repeatreview409ACKtruthful, failedpersistence stillnotACK.
6. OCRsyncproviderHTTPoffeventloop,stream128KiBcap+35sdeadline.
7. Personaljoincodeclearedonlogout/scopechanges,checkversionafterawaitrefreshbeforeexposingnewcredential.
8. Providertransport/timeoutsclassifiedAI_PROVIDER_UNAVAILABLE/AI_TIMEOUT,no raw response or key logs.

## Actual evidence / limitations
Reviewerfullisolated224pass4PGdeselected1warning22.75sbeforelast2providerchecks;provider26targettestsPASS1.14s. Connectors76passed3.81s. Latest full browser74enumerated70PASS4explicitliveSKIP0FAIL3.5min onnewUIspare3110/currentAPI,desktop35+2/mobile35+2. Actualjudgecreate/join/rejoinand5fixturelifecyclepassed,richcards/mobile/credentialcleanupcovered; no provider calls. Final full PostgreSQL suite230passed1deprecationwarning23.08s, capturedinexternalrunlog. StrictreleaseZIP270reviewedfilessecret-scan0findings; fourinitialmatchesreviewednonsecretwording/image-tagsandremovedwithoutblanketallowlist.
ActualCPUASRappuploadpublicEnglishsampleHTTP2004.18s; notVietnamese/diarizationbenchmark.
Actualrealmodelisolatedmeetingextraction2items37.33s; realmodel+shortlist+memory+canonicalprocess2tasks2proposals59.19s. Earlieractualasyncmeetingjob16f530c1-327a-48af-9aa5-c2ba2627c964failed/runningat3attemptsafter230s; source422chars1chunk,read-onlyretrieval/memoryverified, exactoriginalexceptionnotrecovered. Do noteraseorclaimthisfailedgatepassed. Repeatfreshjobafterruntimefreeze.
Contributor120eventbenchmarkartifactreviewed, reportedB2operationaccuracy70%; smalladversarialguardpass notuniversal100%safetyguarantee. No independentdataset/userstudyclaim.

## Deployment / judge access
ActualSSHDec3 worksfrom117.5.143.190; VPSactive /opt/followthrough-releases/d82bdb0 and all7containersup, publicreadyHTTP200. Backups/stagedrelease/onlychangedservicerestart per FINAL_DEPLOYMENT_PLAN.md; don'toverwrite.env ordeletevolumes. Existinglocal+cloudSlackreceiversmustnotrunconcurrentlyforsameapp; chooseoneauthoritativeworker beforelivejudge.
Judgeguide JUDGE_SLACK_GUIDE.md: separatekindshowcase/channel, verifiedordinarymembers, no operator/root/providercredentials,inviteorhostedscreen-sharefallback. HubjointrialindependentforjudgeswithoutSlack.

## Actual public deployment acceptance
Deployed reviewed commit a84498d to /opt/followthrough-releases/a84498d, backup final-20261203T104008Z; preserved93existingtasks/env/router/DBvolume. APIhealthy, sixpublicroutes200aftertransientrestart502. LocalSlackreceiverstopped. RealpublicHTTPSmeeting29.94sPASS2tasks(An05Dec/Tuấn06Dec),unknownownerpendingclarification,negateddecisionnotcreated,minutes2confirmed. Realpublicbrowserdemostart/Today/workflownavigationPASSzeropageerrors. Sanitizedresult evaluation/live_meeting_multitask.json. This acceptance supersedes pendingnewruntimegate, not earlierfailedlocalproviderobservations.

## Still open
ActualGoogleOAuthconsent/eventwrite, nativeDiscordinstallation, latency/providerstability, fullmulti-taskasyncacceptance, newreleaseexternalbrowserafterdeploy. Theseareexplicitgates,notpermissiontoinventdemoresult. No moreplatform/dashboardfeaturesbeforedeadline.
