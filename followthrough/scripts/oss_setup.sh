#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

COMPOSE_FILES=(-f compose.yaml -f compose.oss.yaml)
if [[ "${USE_GPU:-0}" == "1" ]]; then
  COMPOSE_FILES+=(-f compose.oss.gpu.yaml)
fi

LLM_MODEL_NAME="${OLLAMA_LLM_MODEL:-qwen2.5:7b}"
EMBED_MODEL_NAME="${OLLAMA_EMBED_MODEL:-nomic-embed-text}"
ASR_MODEL_NAME="${LOCAL_ASR_MODEL:-tiny}"

echo "[1/4] Building and starting open-source FOLLOWTHROUGH stack..."
docker compose "${COMPOSE_FILES[@]}" up -d --build --wait db ollama asr api worker sink web

echo "[2/4] Pulling Ollama LLM model: ${LLM_MODEL_NAME}"
docker compose "${COMPOSE_FILES[@]}" exec -T ollama ollama pull "${LLM_MODEL_NAME}"

echo "[3/4] Pulling Ollama embedding model: ${EMBED_MODEL_NAME}"
docker compose "${COMPOSE_FILES[@]}" exec -T ollama ollama pull "${EMBED_MODEL_NAME}"

echo "[4/4] Preloading faster-whisper CPU ASR model: ${ASR_MODEL_NAME}"
docker compose "${COMPOSE_FILES[@]}" run --rm --no-deps asr /app/.venv/bin/python preload.py "${ASR_MODEL_NAME}"

echo "Ready!"
echo "  Web Hub : http://127.0.0.1:3100"
echo "  API Docs: http://127.0.0.1:8100/docs"
echo "  Readiness: http://127.0.0.1:8100/ready"
