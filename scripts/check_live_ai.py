"""Owner-invoked live-provider smoke; never runs a paid call without --allow-live.

Run from backend: uv run python ../scripts/check_live_ai.py --allow-live
Uses only the existing fictional demo fixtures. Never prints keys or raw model output.
Without flag it validates configuration only and reports NOT_RUN truthfully.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live", action="store_true", help="Explicit owner permission to send synthetic data to configured provider; charges may apply")
    args = parser.parse_args()
    from app.config import settings
    print(json.dumps({"configured": settings.llm_configured, "live_requests": "NOT_RUN"}))
    if not args.allow_live:
        print("Configuration-only check. Live requests require explicit owner --allow-live; no request sent.")
        return 0
    if not settings.llm_configured:
        print("Live verification unavailable: configure LLM_BASE_URL, LLM_MODEL, LLM_API_KEY securely.")
        return 2
    from app.services.analysis import analyze
    cases = json.loads((ROOT / "data/demo_cases.json").read_text())[:3]
    failures = 0
    for case in cases:
        start = time.perf_counter()
        result = await analyze(case["text"], consent_to_process=True, source_type="DEMO_CASE")
        grounded = all(any(m.message_id == e.message_id and m.text[e.char_start:e.char_end] == e.quote for m in result.messages) for e in result.evidence)
        passed = result.model_status == "LIVE_AI" and result.verdict == case["label"] and grounded
        failures += not passed
        print(json.dumps({"synthetic_case_id": case["id"], "model_status": result.model_status, "verdict": result.verdict, "expected": case["label"], "quotes_grounded": grounded, "evidence_count": len(result.evidence), "latency_ms": round((time.perf_counter()-start)*1000, 2), "pass": passed}))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
