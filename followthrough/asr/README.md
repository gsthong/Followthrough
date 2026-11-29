# Local CPU ASR (optional, actual model path)

Small standalone OpenAI-compatible transcription endpoint, no dependency on LLM credentials. Model inference is real faster-whisper, not fixture output. User recordings must have explicit capture/processing consent in the upstream FOLLOWTHROUGH API. Bind this service to loopback or a private container network; never expose its dummy development token publicly.

## Install / preload / run

```sh
uv sync --frozen --python 3.12
HF_HUB_DISABLE_XET=1 uv run python -c "from faster_whisper.utils import download_model; download_model('tiny', cache_dir='.cache')"
LOCAL_ASR_API_KEY=followthrough-local-asr-only LOCAL_ASR_MODEL=tiny \
  uv run uvicorn app:app --host 127.0.0.1 --port 8200 --workers 1 --no-access-log --no-proxy-headers
```

Use one Uvicorn worker only: in-process busy flag allows one transcription at a time. Preload is explicit and downloads public model assets only. Runtime child has `HF_HUB_OFFLINE=1`, local-files-only loading and no inherited user/model credentials. Settings: `LOCAL_ASR_API_KEY` required local auth token; `LOCAL_ASR_MODEL=tiny` (allowlist tiny/base/small); `LOCAL_ASR_CACHE` defaults this directory's `.cache`. Model name posted by client must match configured server model; arbitrary model IDs/URLs cannot trigger downloads.

Upstream integration uses ASR_BASE_URL=http://127.0.0.1:8200/v1, ASR_MODEL=tiny and the chosen local token as ASR_API_KEY. A container cannot reach the host's loopback with its own127.0.0.1; use a private ASR container/service or an explicitly authorized host bridge/network arrangement. This service has no LLM API key and must not be configured with one.

Routes:
- GET `/health`: process health and CPU/int8 engine metadata, not a promise model weights are cached.
- POST `/v1/audio/transcriptions`: bearer token, multipart file/model/response_format=json, optional language ISO code. Returns `{text,language}`. No diarization, speaker names, auto-ingestion, translation tool or external write.

Limits:15MiB audio,16MiB total request,120seconds audio,80second wall deadline,70second kernel CPU limit,3GiB worker address-space limit,2CPU threads,128KiB output,20,000transcript characters. Temporary audio is written into a private TemporaryDirectory then removed on return/failure; process killed/reaped on timeout/cancel. Native PyAV decode runs only inside child. Duration must be inspectable; unsupported/unreadable files fail rather than inventing transcript. Model reloads per request from disk cache, avoiding permanently resident workers. CPU/RAM bounded but latency includes model load. Spool threshold16MiB means accepted multipart buffers stay RAM. No raw audio/text logs, no access logs in documented command. Set /tmp tmpfs in deployment if disk-residency avoidance is required; cleanup is not forensic secure erase.

## Verified execution (2026-11-28)

- faster-whisper1.2.1, CTranslate2 4.9.1, CPU `int8`, PyAV16.1.0. PyAV19.0.2 initially broke `av.open(metadata_errors=...)`; explicit compatible `av>=11,<17` resolves the observed failure.
- Downloaded multilingual tiny snapshot `d90ca5fe260221311c53c58e660288d3deb8d356`; local cache156,408,303bytes including model/tokenizer/config files (about149.2MiB). No GPU or PyTorch installed by this project; PyAV/CTranslate2/ONNX CPU dependencies installed from locked wheels.
- Actual11second public JFK audio: worker exit0, elapsed4.690seconds, peak child RSS417,312KiB (about407.5MiB).
- Actual HTTP request to loopback8200: health200, transcription200, elapsed4.829seconds. Returned English: “And so my fellow Americans ask not what your country can do for you ask what you can do for your country.” This was model inference, not preset transcript.
- `uv run pytest -q`:4passed in1.02seconds (mock worker/isolated HTTP behavior; separate from real model smoke).
- `uv run ruff check app.py worker.py tests`:All checks passed.
- Actual transcripts/measurements saved in `actual-smoke.json` and `actual-http-smoke.json` for public fixture only. No private user audio used.

This proves one English speech fixture and functioning local inference/HTTP path, NOT Vietnamese accuracy, multilingual benchmark quality, production throughput or complete upstream/browser integration. Tiny multilingual supports Vietnamese per model card but may miss informal Vietnamese, accents, noise and multiple speakers. Always review/edit transcript before task extraction. No speaker attribution is inferred. If higher accuracy needed, preload small with separate measured resource/latency tests before changing deployment.

## Provenance / licenses

- faster-whisper: [official README](https://github.com/SYSTRAN/faster-whisper), [MIT license, copyright2023SYSTRAN](https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/LICENSE). CPUint8 and PyAV decoding documented upstream.
- Tiny converted weights: [Systran/faster-whisper-tiny model card](https://huggingface.co/Systran/faster-whisper-tiny), MIT; converted from OpenAI Whisper tiny, multilingual including Vietnamese. Cached weights excluded from Git/source package.
- Public speech fixture: [OpenAI Whisper tests/jfk.flac](https://raw.githubusercontent.com/openai/whisper/main/tests/jfk.flac), distributed in [Whisper MIT repository, copyright2022OpenAI](https://raw.githubusercontent.com/openai/whisper/main/LICENSE). Historical public JFK speech recording; used as an upstream test artifact, not a private recording or account scrape. SHA256 `63a4b1e4c1dc655ac70961ffbf518acd249df237e5a0152faae9a4a836949715`. File size1,152,693bytes.
- `THIRD_PARTY_LICENSES.txt` contains upstream MIT notices. Dependency licenses remain in installed distributions; this project does not relicense bundled FFmpeg/PyAV or claim exclusive model ownership.

Dockerfile build context is this directory. Mount preloaded writable cache at/cache, inject LOCAL_ASR_API_KEY at runtime, keep network private and run one worker. Docker recipe supplied; not claimed built/run unless final integration report verifies it.
