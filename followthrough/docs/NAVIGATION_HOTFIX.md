# Public navigation/onboarding hotfix

## Report and reproduction
Owner screenshot public /integrations displayed Welcome screen for every sidebar item. Actual browser reproduction: before session /v1/session401 and nine other parallel private endpoints401; Shell replaces all children with Welcome when session=null. Clicking Start produced201 then integrations rendered correctly; authenticated menu navigation waitedforURL/tasks and headingCôngviệc worked. Therefore not proven globalrouterfailure; real onboarding/navigation UX defect.

## Targeted change
- Initial refresh fetches session before other protected resources, no ten-request401 storm.
- Clicking navigation without session explicitly opens isolated demo then preserves selected destination; no automatic AI capture/providercall.
- Direct deep link gate names requested destination and explains need for workspace instead of indistinguishable landingpage.
- start returns success/failure, errors remain visible, retry possible; avoid claiming navigation succeeded after failedsessioncreate.
- No change to private tenant auth, no anonymous private task access.

## Actual verification
6/6PlaywrightPASSdesktop/mobile onlatestproductionbuildspare3110againstactualAPI8100. FreshsidebarKết nối createsisolatedsessionandopensintegrationpage;manualtaskcreateworks. DirectDựánlinkshowsdestinationgateandretainsrouteafterstart. ExplicitSIMULATED429failurevisible,subsequentretryusesactualAPIandopenscorrectpage. InitialunauthrequestsnowonlyGETsession,nottenprivate401s. Typecheck/buildPASS. Spare3110serverstopped/collected. NoLLMcalls. PublicDocker3100notupdatedyetdueSSHblock.

## Deployment boundary
PublicHTTPScurrently200; SSHsourcechangedto185.183.34.167 whileAWSrulepreviously117.5.143.190/32. ActualSSHbannerexchangetimeout. HotfixcannotbeclaimeddeployeduntilSSHaccessrestoredandpublicbrowserrerun. OwnerneedsaddnarrowSSHsource185.183.34.167/32,not0.0.0.0/0. NoAWScredentialsavailabletochangeSecurityGrouponownerbehalf.
