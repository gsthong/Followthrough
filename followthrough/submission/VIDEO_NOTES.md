# Actual product recording — preparation and provenance

Owner: frontend-engineer, scoped to `scripts/record_demo.mjs` and this file. Updated 2026-11-30, Asia/Ho_Chi_Minh. **Latest actual release video completed:129.96s, CPU ASR real + controlled DEMO_FIXTURE workflow + current graph UI.** Live-LLM attempt remains incomplete; do not call the local video a live-LLM or connected-messenger demo.

## Verified preparation

- `node --check followthrough/scripts/record_demo.mjs`: exit0.
- `node followthrough/scripts/record_demo.mjs`: safe ready-only output, exit0, no browser/model calls.
- Installed Playwright1.65.1 resolved from existing apps/web package using `createRequire` (no new dependency/package edits).
- Chromium executable resolves to existing Playwright cache.
- ffmpeg/ffprobe n9.0.2 available, both version commands exit0; libx264 enabled.
- Read prior actual live evidence: capture requests19.70/30.76/27.66s and assistant24.07s in evaluation artifacts. These are previous observations, not promises of recording latency.

## Authorized run (lead signal required)

```sh
node followthrough/scripts/record_demo.mjs --run-authorized-live
```

Default local URL `http://127.0.0.1:3100`; optional `DEMO_BASE_URL` must still use localhost/127.0.0.1. Does not start/replace app/API/Docker services. Use a managed harness job, collect output and inspect the actual video before publishing.

## What script records

Continuous real Playwright browser video1440×1000,1× speed. No mocked API response, generated still frames, fake messenger UI, hidden alternate product, inserted success, or speed manipulation. Route interception only enforces maximum **one application capture request and one application assistant request**, forwarding permitted requests unchanged. Adapter-level bounded retries may mean more provider HTTP requests; the application request budget is not a claim of exactly two network calls inside adapters.

1. Open actual local product and create fresh isolated fictional demo workspace. Existing seeded content is labeled synthetic.
2. Set observe/review policy through actual workspace API.
3. Paste new fictional custom commitment, explicitly `fixture_mode:false`; show consent and actual AI job loading.
4. Require succeeded job with LIVE_AI, show actual proposal/source and accept it through product UI.
5. Ask one actual assistant question with consent, require LIVE_AI response, open a citation if returned.
6. Show actual integration statuses and task board. No claim that Telegram/Slack/Trello is installed, no messenger clone, no ASR claim unless a separately verified authorized path is added later.

Intended duration130–165s. Watchdog closes browser at170s. MP4 accepted only if ffprobe confirms≤180s and script reaches real success. Failure is preserved as incomplete recording with metadata, never called completed. Long provider failure may stop early rather than fabricate success or silently retry a second paid application request.

## Output and checks

Each run creates unique directory `submission/recordings/<UTC timestamp>/` with:

- Playwright original WebM plus `actual.webm` copy: actual browser recording.
- `actual.mp4`: ffmpeg libx264 transcode, yuv420p, no audio track, no speed change or overlays.
- `recording.json`: success/failure, actual ffprobe duration, application request counters, observed chapter timestamps and limitations. Contains no cookie, session token, provider key or raw HTTP payload.

No narration/audio is recorded by this script. Chapter captions are provenance metadata, not fabricated product features. Lead may add clearly explanatory subtitles/narration later; must preserve actual UI frames and disclose any acceleration. Recording alone does not prove public hosting, physical microphone capture, live Telegram install, or AI quality beyond this specific fictional journey.

## Actual incomplete attempt — 2026-11-28

Observed lead-run directory `recordings/2026-11-28T13-37-15-465Z/`. `recording.json` reports completed:false, duration97.64s, capture1, assistant0; failure: `Live capture did not produce LIVE_AI within recording budget.` This MP4 is actual browser evidence of an incomplete flow, **not a completed demo deliverable**.

Frontend owner read metadata and inspected actual frame at90s. New custom text, Bảo actor and consent were visible; UI honestly reported no result after one minute. Selectors reached and submitted capture correctly. No locator failure or fabricated success seen. Lead independently reported worker PROCESSING_FAILED; provider cause remains under lead diagnosis. Extending80s job wait to110s is not a fix for provider failure and would consume assistant's remaining≤180s budget.

No retry or new model call performed by frontend owner after inspecting this failure. An alternative using a previously live-created task must explicitly say it was created in an earlier check; manual/fixture fallback must be visibly labeled and must not be passed off as a new live AI result. Keep the failed attempt and its metadata for audit, not judge-facing success claims.

## Explicit local-verified recording mode

`node followthrough/scripts/record_demo.mjs --record-local-verified` is a separate honest mode, authorized by lead after real app ASR gate succeeded. It makes **zero live LLM calls**: all5 task ingests must set fixture_mode:true, assistant requests are blocked. It uploads existing public JFK WAV sample selected by `DEMO_AUDIO_FILE` (release default `/tmp/followthrough-public-jfk-release.wav`; older recording used `/tmp/followthrough-public-jfk.wav`) through actual product UI to local CPU ASR, requires LIVE_ASR+ingested:false and non-empty editable transcript, then separately demonstrates explicitly labeled DEMO_FIXTURE canonical lifecycle, source/history/undo and actual integration statuses. Public audio is not private meeting recording; no microphone is opened. API fixture processing is real but is not live contextual LLM inference or messenger install.

Mode metadata is `LOCAL_CPU_ASR_AND_DEMO_FIXTURE`. Raw video stays continuous1×, no fake frames/overlays/audio track. Captions in recording.json explicitly separate CPU transcription from fixed extraction. A successful local video is a usable actual product demonstration, **not evidence that live LLM is currently working or that Telegram is connected**. Record authorization received only after API ASR configured:true and actual public-audio upload succeeded via lead gate. Actual run outcome will be documented after ffprobe and frame inspection.

## Completed actual local video — verified 2026-11-28

Deliverable: `recordings/2026-11-28T13-49-34-709Z/actual.mp4`. Original actual browser `actual.webm` and `recording.json` retained beside it. Run command `node followthrough/scripts/record_demo.mjs --record-local-verified` returned exit0 with completed:true, duration129.92s, capture5 fixture requests, assistant0, failure:null. **Zero live LLM calls.**

Independent ffprobe observed H.264 video1440×1000, duration129.920000s, no audio stream. Continuous1× browser video; no generated/inserted still frames, overlays, acceleration or fake messenger client. Actual selected frame18s shows real upload/transcription loading; frame82s shows same canonical task, source count5, history count6 and compensating undo back to blocked. ASR response validation required LIVE_ASR, ingested:false and non-empty text before advancing. No private mic recording occurred.

Observed chapters: public-audio selection9.5s; explicit separation ASR vs fixed extraction23.9s; fixture steps32.4/41.3/50.8/60.3/69.8s; same-ID history/undo83.5s; disconnected external integrations90.0s; final real task board through129.9s. Product UI itself visibly labels DEMO_FIXTURE during extraction. JSON captions also state limitations; they are not subtitles embedded in video. Lead may add truthful explanatory narration/subtitles separately.

A first local attempt `recordings/2026-11-28T13-48-00-646Z/` failed47.88s because recorder checked proposal count before authenticated Inbox finished loading. It remains completed:false and is **not** the deliverable. Script fixed by waiting for actual Inbox heading/data before checking proposals; no product output was fabricated. Earlier live-LLM97.64s failure also remains preserved.

This video is suitable as a truthful local product/workflow demonstration, not a claim that live LLM is currently available, Telegram is installed, ASR is benchmarked in Vietnamese, physical recording works, or public deployment is verified. The public JFK sample is an existing public speech example; exact reuse/license sourcing must accompany final submission assets through lead's third-party notices.

## Final release recording — 2026-11-30

**Use this latest deliverable:** `recordings/2026-11-30T01-48-12-504Z/actual.mp4` with same-directory `actual.webm` and `recording.json`. Command `DEMO_AUDIO_FILE=/tmp/followthrough-public-jfk-release.wav node followthrough/scripts/record_demo.mjs --record-local-verified` returned exit0, completed:true, duration129.96s, capture5fixture requests, assistant0, failure:null. No live LLM call; actual CPU ASR request to current product backend, not an audio mock.

Independent ffprobe confirms H.264 video1440×1000, **129.960000seconds**, no audio stream. Continuous1× raw browser capture/transcode, no overlays, inserted stills or acceleration. Lead held Docker services stable after final browser44passed/2skipped and Postgres backend144passed; recording itself is not a substitute for those test reports.

Actual chapter times from metadata: public JFK audio upload9.63s, returned editable transcript before22.19s, labeled fixture workflow31.20/39.74/48.19/58.33/68.09s, canonical source/history/undo81.68s, current workflow graph82.60s, actual disconnected-provider status95.57s, real task board through129.96s. Frame25s inspected: visible DEMO_FIXTURE disclosure; frame86s inspected: actual workflow count5sources/5processed/4tasks with no invented dependency edges. This scene demonstrates graph availability, not a fabricated dependency relation.

`DEMO_AUDIO_FILE` is now configurable, defaulting to the approved release public sample path. Script uses exact combobox role and waits for Inbox data before accepting proposals; source changes limited to recorder and this note, no product edit. Original failed97.64s live-inference and47.88s local-recorder attempts remain preserved and must be excluded from completed submission video selection. Previous completed129.92s Nov28 video is historical, superseded by this refreshed release recording.

Boundaries remain explicit: this completed video uses **controlled task extraction**, not live LLM inference; no live Slack/Telegram/Discord/Trello install, physical mic recording, Vietnamese ASR benchmark, public hosting or automatically sent report is established by these frames. Public deployment and prior live-AI evidence are separately owned/reported by lead. Raw recording JSON captions are provenance only, not burned-in subtitles. Lead may add accurate narration/subtitles to a separately named copy while preserving truthful disclosure.

## Remaining execution gate

Local-verified recording gate is complete as above. Live-LLM recording remains blocked on current provider inference readiness; catalog HTTP200 alone does not establish successful extraction. Do not retry paid/live calls without lead signal. No live Telegram token or official client integration proof exists in this video. Public release and contest-final live-AI claims require separate verification.
