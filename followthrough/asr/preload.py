"""Explicit allowlisted faster-whisper model preloader for offline/container ASR cache."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ALLOWED_MODELS = frozenset({"tiny", "base", "small"})
ROOT = Path(__file__).resolve().parent


def preload_model(model_name: str | None = None, cache_dir: str | Path | None = None) -> dict:
    chosen = (model_name or os.getenv("LOCAL_ASR_MODEL", "tiny")).strip()
    if chosen not in ALLOWED_MODELS:
        raise ValueError(f"Unsupported ASR model '{chosen}'. Allowed: {sorted(ALLOWED_MODELS)}")
    target_cache = Path(
        cache_dir if cache_dir is not None else os.getenv("LOCAL_ASR_CACHE", str(ROOT / ".cache"))
    ).resolve()
    target_cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from faster_whisper.utils import download_model

    snapshot_path = download_model(chosen, cache_dir=str(target_cache))
    return {
        "model": chosen,
        "cache_dir": str(target_cache),
        "snapshot_path": str(snapshot_path),
        "ready": True,
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    model_arg = args[0] if args else None
    try:
        result = preload_model(model_arg)
    except ValueError as exc:
        print(json.dumps({"ready": False, "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
