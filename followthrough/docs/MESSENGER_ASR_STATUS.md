# In-messenger and ASR milestone — 2026-11-28

## Actual implemented messenger surface
FOLLOWTHROUGH now has an official Telegram bot adapter and canonical DB bridge, not a clone of Telegram or a fake web chat. Normal enrolled-chat text goes into the same SourceEvent/Job/worker/task/proposal pipeline as Hub and Slack. In-chat task list, mine/today, grounded /ask, pause, proposal accept/reject, task view/undo and asynchronous job feedback are implemented. Telegram update parsing preserves edits/replies and forwarded/anonymous ownership uncertainty. Voice messages require explicit enrollment voice_consent and use the same real ASR adapter.

No Telegram bot token supplied: **installed/live Telegram is NOT verified**. 26 adapter HTTP tests and3 canonical bridge tests pass with simulated messenger transport. This proves code/contracts and shared mechanics, not receipt on Telegram servers. Slack remains official app API integration implemented earlier, not an open-source Slack replacement. Zalo OA requires authorized official capabilities; no personal-session scraping or unofficial full-inbox access.

Official reference checked: https://core.telegram.org/bots/api . Open-source Bot API server is optional and unnecessary for normal bot; cloning full messenger would add deployment work without granting access to user chats.

## Actual CPU ASR
- faster-whisper1.2.1, multilingual tiny converted MIT weights, CPUint8/two threads, compatible PyAV16.1.0 (PyAV19 broke metadata_errors argument in actual test).
- Public model cache156,408,303bytes, excludedGit. NoGPU/PyTorch requirement added.
- Real11second OpenAI Whisper JFK public test fixture (English, MITrepo) transcribed correctly by worker4.690sec, peakRSS417312KiB (~408MiB); HTTPservice2004.829sec.
- Actualproductionapp `/v1/meetings/audio` → localASR → `LIVE_ASR`, HTTP2003.70sec; `ingested:false` preserves review/edit before commitment extraction. Response/evidence in evaluation/live_asr_app.json.
-4ASRservice unit tests,5shared audioadapter tests previouslypassed; dependency audit reports0knownvulnerabilities. This doesnotprove Vietnameseaccuracy/diarization/longmeetingperformance.
- ASRservicecurrentlyhostloopback8200, explicitlystartedlocalprocess. Itusesseparatelocaldevelopmenttoken, neverLLMkey. ConfigureASR_BASE_URL/MODEL/KEY onlyignoredserverdotenv. Atmost120saudio/15MiB, oneconcurrentrequest, childdeadline80s/CPU70s/memory3GiB, tempcleanup. Notbackgroundserviceguaranteeafterharnessshutdown; startcommandinASRREADME.

## Actual video attempts
First requestedlive recording reallycaptured97.64sec but failedmodeljobtimeout, `completed:false`; notpublishedascompleted. Providercatalogstill200butlatestextractReadTimeout75sec, so nofabricatednewsuccess. EarlierNov27liveAI3eventsmoke/assistantstillactualhistoricalevidence, notcurrentavailabilityguarantee.
Secondlocalverifiedrecordingmode usesrealCPUASR plusclearlylabeledDEMO_FIXTURE lifecycle, noLLMcalls/nofakeTelegramUI. Finalduration/completionmustcome fromrecording.json+ffprobe afteractualcapture. Video isnotliveTelegraminstallationproof.

## Exact next external input
For actual Telegram demo: owner creates bot in @BotFather, sets TELEGRAM_BOT_TOKEN securely, authorizesgroup/chat/userandparticipantconsent; operatorenrollsresource andstartsbotpoller. No tokeninchatorvideo. Slackrequiresanalogousappinstall/token. Publicdeployrequiresseparateownerpermission/account. CPUASRworkswithoutpaidASRcredentials.
