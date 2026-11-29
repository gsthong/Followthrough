# Telegram in-messenger assistant — official Bot API, shared canonical engine

This is a bot inside Telegram chats, not a replacement Telegram client or web-only mock. Telegram adapter and DB bridge are implemented; live Telegram remains unverified until owner supplies a BotFather token and authorizes a chat/user. No personal-account session scraping or unofficial Zalo login.

## What works in code
- Official getMe/getUpdates long polling, no public webhook URL required for local use.
- Operator-enrolled chat/user/project only; mapped identities and same canonical DB/jobs/engine as web and Slack.
- Ordinary text in enabled chats enqueues source/job; worker resolves task/proposal. Edited messages preserve object/revision; retries do not duplicate canonical work.
- In-chat /help /tasks /mine /today /ask question /pause. /ask queries actual workspace assistant; not a separate task store.
- Proposal accept/reject keyboard uses proposal IDs; task view/undo keyboard uses canonical task IDs and version checks.
- Processing acknowledgement and result feedback in chat, durable at-most-once result marker; uncertain sends not blindly repeated.
- Voice requires separately enabled voice_consent, bounded official file download, real ASR; transcript then passes shared live extraction. Forwarded/anonymous source does not become sender ownership.

## Owner setup
1. Create bot with official @BotFather; put TELEGRAM_BOT_TOKEN only in ignored followthrough/.env. Do not paste token in chat/Git/video.
2. Provision private workspace via existing operator API. Set strong APP_SECRET server-side; retain private workspace session.
3. Add bot to your authorized group or start private chat. Configure Telegram privacy mode deliberately: bot cannot read arbitrary personal inbox; group receipt depends on bot settings/permissions. Explain consent to participants.
4. Operator+workspaceadmin POST /v1/integrations/telegram/connect with X-Operator-Token and Bearer workspace session, body {chat_id,user_id,project_id,consent_to_process:true,voice_consent:false}. getMe verifies token; chat binding is an explicit operator grant, not proof bot already received a real message.
5. Start `docker compose --profile messenger up -d telegram`. With host-local provider add `-f compose.local-provider.yaml` after basefile. Bot exits honest TELEGRAM_SETUP_REQUIRED when token absent.
6. Send a normal commitment, inspect in-chat acknowledgement/result and same task in Hub. Send revised deadline then duplicate reminder; confirm same UUID. Use buttons to accept/reject/view/undo. Enable voice only after consent and verified ASR.

## ASR local
CPU faster-whisper tiny service at loopback8200 now verified with a public11secondEnglish fixture. API audio upload→ASR actualHTTP2003.7s; not Vietnamese accuracy benchmark. Tiny multilingual model supports Vietnamese but recordings must be reviewed when uncertain. No inferred speaker identities. Telegram OggOpus accepted by sharedadapter.

## Verification boundaries
Connector tests use fake official HTTP; bridge tests use fake messenger transport with real canonical DB/worker. Those are not installed live Telegram proof. No TELEGRAM_BOT_TOKEN was provided at this milestone. No claims about live messages/callback success until actual sandbox checks.

Official docs: https://core.telegram.org/bots/api and https://core.telegram.org/bots/faq . Telegram open-source server/client code is not needed to implement an official bot. Slack is an app API integration, not an open-source Slack service. Zalo OA can be a later authorized connector; GitHub repositories do not grant personal-chat access.
