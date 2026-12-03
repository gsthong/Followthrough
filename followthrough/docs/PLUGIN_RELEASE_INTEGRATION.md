# Plugin-first integration review —2026-11-30

## Actual GitHub state inspected
PR1merged;PR2–PR6open;PR7closedwithoutmerge. Contributor fix/pr-review-bugs01e4991 contains three additional commits based on9d8de28, not a completed merge into mainproduct. Preserved these histories by fast-forward into integration/plugin-release, no reset/discard.

## Retained contributor work
Delivery backlog SQL filtering, stale claim terminal handling, cancelled prerequisite policy correction, public /gioi-thieu product landing, optional read-only /nhan-su HR view with swappable data sources. Root remains ControlCenterentry; publiclandingseparateexistingroute, no completedOAuthinstallclaim.

## Verified corrections during integration
- Telegram per-job lock/reload before durable delivery intent, not stale querysnapshot.
- Delivery naive timestamps normalizedUTC; malformed timestamps terminaluncertain not sendercrash. Cleanupbounded500orderedrows, not guarantee every stale entry checked per tick.
- Discord native buttons now sent with workerfeedback; officialSDKon_interaction defersACKthenchecks enrolledguild/channel/user,canonicalauthorityandexpectedversion,uses sharedmessenger actionservice foraccept/reject/view/undo. No model or duplicate taskstore.
- Slack text prefix no longer replaces verifiedplatformactor; meeting speakerlabels remain evidence notadminauthority.
- HR demo workspace must label syntheticdata, scopechange clearsoldresults and ignores stale responses. No salary/performance/capacity claims; HR is optional controlcenter, not plugin core.

## Observed tests
Initialintegratedisolatedbackend148passed4PGdeselected1warning21.84s. Deliveryfixes27targetedpassed5.28s. Nativeaction/Discord/Slacktargeted21passed2.47s beforeactorregressionaddition. Final full backend with PostgreSQL155passed1deprecationwarning15.07s. Landing/HR desktop/mobile8of8passed18.6s, build/typecheckPASS, npm audit0. Sources reviewed and originalHRtests preserved; no liveprovider calls. Discordproject-routeguardaddedbeforefinalruntimebuild. No live messenger credentials supplied/no installedSlackDiscordverified.

## Final integration validation
Fullbackend155passedincluding4Postgres1warning15.07s;finalsmallreplycopy13targettestsPASS2.16s. Connector65passed3.41s. LandingHR8/8PASS18.6s. NativecallbackiswiredinmaintainedSDKbuttestsrunsharedcanonicalservice,notliveDiscordGateway. Appreadonlyhealth/landing/HRHTTP200local. Full54browsercompletedstableAPIe200/web1023:52passed2explicitlive-skipped2.4min,desktop26+1skip/mobile26+1skip. No regressions/newmodelcalls; fixturedesktop19.8s/mobile17.7s. AllconnectorcredentialpresencechecksABSENTNov30evening.

## Open acceptance
Realbotinstall/nativecallbacks,externaldestinationwrite,cloudindependentprovider,updatedAWSreleaseafterSSHrestored. No PRstate or offlineSDKtests substitute for these gates. PublicPRsourceisprivateGithubrepo, secretsneverincluded. New integrationPR must compare againstfollowthrough notoldBEFOREmaster. HRdatafallbackexplicitlysample andbounded,notenterpriseHRsystem.
