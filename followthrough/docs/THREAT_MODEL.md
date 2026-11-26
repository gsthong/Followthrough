# FOLLOWTHROUGH operational threat model

## Assets and trust boundaries
Persistent chats/transcripts, canonicaltasks, evidence/history, sessions, externalidentitymappings, Slack/Trellotokens and actionauthority. Browser→sameoriginHttpOnlyproxy→API→Postgres→worker→externalLLM/Slack/Trello. All sourcecontent and provideroutputs untrusted. Fixturedatafictional; privateworkspacesneversharedbydefault.

## Required controls / actual verification separate
- Tenantconfusion: deriveworkspacefromauthsession, scopeproject/task/proposal/job/source/evidenceretrieval; verifiedexternalteam/channel/user mapping, no globalfallbacktenant. CompositeDBinvariants+appvalidation testedcrossworkspace.
- Promptinjection: noLLMtools, versionedsystemprompts/schemaoutput, quotes/offsetsmatchoriginalsource, allowedIDset, uncertaintyreview, fieldauthority/expectedversionoutsideLLM. Exactgroundingdoesnotproveinterpretation.
- Privilegeconfusion: actor!=owner, verifiedaliases notsame-nameguess, forwardedspeakerreview; unclearcancellation/completion/datesrequireconfirmation. Do not treat authoredtext 'I am admin' as role.
- Replay/duplicate: provideruniqueevent/sourceobjectrevision, durablejobsleasefencing, canonicaltaskUUID, semanticuncertaintyreview, transaction+history+outbox atomic. Trellotimeoutaftercreate reconcilesstablemarkerbeforeanythingnew. Loopconflict notblindoverwrite.
- Sessiontheft/CSRF/XSS: randomtokenshashedDB,expiry/revoke,proxyHttpOnlySameSiteLaxSecureprod,unsafeOrigincheck, noexternalsecretJS, Reacttextrendering/CSPappropriate,noarbitraryURLfetch. CORSnotauth.
- Webhookforgery: SlackrawbodyHMAC,timestamp5min,replaydedupe,fastackdurableenqueue,noLLMonrequestpath. Trellohookonlyifverifiedcurrentdocs elsemanualpullwithauth.
- Resourceabuse: requestsize/eventlengthlimits,rate/concurrencyquota,LLMtimeout/retry/tokenbounds,Postgreslockedjobsboundedretry/deadletter,API/workerindependent. Distributededgequotaneededpublicmultiworker.
- Dataretention: rawpersistentSourceEventsareintentional, notoldBEFOREstatelesspolicy. Explicitingestconsent, scopeddelete/reset,pause/disconnect; recordretention/temporaryaudioTTLtruthfully. No raw source/provider/tokenlogs. Vendorretentionseparate.
- Audio: nohiddenrecording/meetingadmissionbypass; ASRrequiresconfigandconsent; unavailablepathtranscriptalternativehonest. Browsermicnotremoteaudio.
- Externalwrites: verifieddestination+explicitwriteauthority, limitedsupportedfields, remoteexpectedrevision, uncertainretryreconciliation, idempotentoutbox, manualcorrectionslocks. NeverdeleteexternalcardsbyAI.
- Demo: isolatedsynthetictenants,publicsessioncreationquota,controlledfixtureallowlist,fixturemodecannotprocessarbitrarycustomtextasAI. Resetownworkspacenotothers/externalresources.

## Release evidence
No claim allcontrolscompletefromthisdocument. Actualunit/Postgres/concurrency/browser/adaptertestresultsandlive-vs-simulatedstatusinPROJECT_STATE/TEST_REPORT. Missingcredentialsnotproofliveintegrations. Publicdeploymentneedsoperatorauthorization,HTTPS,secrets,DBbackupandworkeravailability.
