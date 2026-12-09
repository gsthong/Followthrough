# Self-Hosting FOLLOWTHROUGH (100% Open-Source Stack)

FOLLOWTHROUGH runs cleanly on your own machine or server with **zero paid API keys** using **PostgreSQL 16**, **Ollama** (local LLM + dense embeddings), and **`faster-whisper`** (local CPU speech-to-text).

---

## 1. Prerequisites

- **Docker** and **Docker Compose v2**
- **RAM:** 8 GB minimum (16 GB recommended when running `qwen2.5:7b` on CPU)
- **Disk:** ~8–12 GB free for Docker images + Ollama model weights + `faster-whisper` cache
- Optional: **NVIDIA GPU** with NVIDIA Container Toolkit for faster Ollama inference

---

## 2. One-Command Open-Source Bootstrap

From the repository root:

```sh
# CPU (Ollama + faster-whisper + PostgreSQL + API + Worker + Sink + Web)
make oss-pull
```

Or from `followthrough/`:

```sh
./scripts/oss_setup.sh
```

With an NVIDIA GPU:

```sh
USE_GPU=1 ./followthrough/scripts/oss_setup.sh
```

What `oss_setup.sh` runs:
1. Builds and starts `db`, `ollama`, `asr`, `api`, `worker`, `sink`, and `web` using `compose.yaml` + `compose.oss.yaml` (and `compose.oss.gpu.yaml` when `USE_GPU=1`).
2. Pulls `OLLAMA_LLM_MODEL` (default `qwen2.5:7b`) and `OLLAMA_EMBED_MODEL` (default `nomic-embed-text`) into the persistent `followthrough_ollama` volume.
3. Runs `preload.py` inside `asr` to download `LOCAL_ASR_MODEL` (default `tiny`, allowlisted: `tiny`, `base`, `small`) into `followthrough_asr_cache`.

Open the web workspace at **`http://127.0.0.1:3100`** and verify readiness at **`http://127.0.0.1:8100/ready`**.

---

## 3. Manual / Custom Configuration

Copy `followthrough/.env.example` to `followthrough/.env` and customize as needed:

### Local Ollama / vLLM / llama.cpp (No API Key Required)

`followthrough/apps/api/app/config.py` permits an empty `LLM_API_KEY` / `EMBEDDING_API_KEY` when the provider hostname is a trusted local/container address (`localhost`, `127.0.0.1`, `::1`, `ollama`, `vllm`, `llama`, `llama-server`, `host.docker.internal`). Remote endpoints still require an API key.

```env
LLM_BASE_URL=http://ollama:11434/v1
LLM_MODEL=qwen2.5:7b
LLM_OUTPUT_MODE=json_object
LLM_TIMEOUT_SECONDS=60

EMBEDDING_BASE_URL=http://ollama:11434/v1
EMBEDDING_MODEL=nomic-embed-text
```

### Hybrid Cloud Primary + Local OSS Failover

You can configure a primary OpenAI-compatible provider and fail over automatically to local Ollama if the primary times out or returns `5xx`:

```env
LLM_BASE_URL=https://api.example.com/v1
LLM_API_KEY=your-key
LLM_MODEL=your-model
LLM_OUTPUT_MODE=json_schema

LLM_FALLBACK_BASE_URL=http://ollama:11434/v1
LLM_FALLBACK_API_KEY=
LLM_FALLBACK_MODEL=qwen2.5:7b
LLM_FALLBACK_OUTPUT_MODE=json_object
```

### Local CPU ASR (`faster-whisper`)

`compose.oss.yaml` wires `asr` internally on the Docker network (no host port exposed) using:

```env
LOCAL_ASR_MODEL=tiny
LOCAL_ASR_API_KEY=followthrough-local-asr-only
```

To upgrade Vietnamese transcription quality (at higher RAM/latency), set `LOCAL_ASR_MODEL=small` before running `./scripts/oss_setup.sh`.

---

## 4. Public HTTPS Reverse Proxy & Production Hardening

Before exposing a self-hosted instance to a team over the internet:

1. Generate a strong `APP_SECRET` (`>= 32` characters, e.g. `openssl rand -hex 32`) and a strong `POSTGRES_PASSWORD` in `followthrough/.env`.
2. Set `APP_BASE_URL`, `FRONTEND_URL`, and `CORS_ORIGINS` to your HTTPS domain.
3. Put **Caddy** (`followthrough/infra/Caddyfile`, which sets `flush_interval -1` for SSE realtime updates) or Nginx in front of `web:3100` with TLS enabled.
4. Keep `followthrough/.env` at `0600` permissions and back up PostgreSQL regularly:
   ```sh
   docker compose -f followthrough/compose.yaml exec -T db \
     pg_dump -Fc -U followthrough followthrough > followthrough-backup.dump
   ```

---

## 5. Optional External Connectors (Opt-In Only)

All external integrations are disabled (`setup_required`) until you configure credentials and complete explicit workspace enrollment:

- **Slack:** [followthrough/docs/SLACK_FIRST_SETUP.md](SLACK_FIRST_SETUP.md) & [followthrough/connectors/README.md](../connectors/README.md)
- **Trello:** [followthrough/docs/INTEGRATIONS.md](INTEGRATIONS.md)
- **Google Calendar:** [followthrough/docs/GOOGLE_CALENDAR_SETUP.md](GOOGLE_CALENDAR_SETUP.md)
- **Discord / Telegram:** [followthrough/docs/DISCORD.md](DISCORD.md), [followthrough/docs/TELEGRAM.md](TELEGRAM.md)
- **Messaging bots profile:** start optional `telegram` and `discord` workers with `--profile messenger`.
