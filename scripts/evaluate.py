"""Run real synthetic checks. Does not imply real-world accuracy.

Run: cd backend && uv run python ../scripts/evaluate.py
LLM baselines are explicitly pending; this runner does not spend model credits.
"""
from __future__ import annotations

import asyncio
import json
import math
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def keyword_baseline(text: str) -> str:
    text = text.lower()
    return "HIGH_CONCERN" if any(x in text for x in ("otp", "chuyển khoản", "đặt cọc", "lợi nhuận", "mật khẩu")) else "INSUFFICIENT_EVIDENCE"


def metrics(rows: list[dict]) -> dict:
    tp = sum(r["expected"] == "HIGH_CONCERN" and r["actual"] == "HIGH_CONCERN" for r in rows)
    fp = sum(r["expected"] != "HIGH_CONCERN" and r["actual"] == "HIGH_CONCERN" for r in rows)
    fn = sum(r["expected"] == "HIGH_CONCERN" and r["actual"] != "HIGH_CONCERN" for r in rows)
    tn = len(rows) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    benign = [r for r in rows if r["expected"] == "LOW_OBSERVED_RISK"]
    ambiguous = [r for r in rows if r["expected"] == "INSUFFICIENT_EVIDENCE"]
    return {
        "count": len(rows), "confusion_high_concern": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "precision": precision, "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
        "benign_false_positive_rate": sum(r["actual"] == "HIGH_CONCERN" for r in benign) / len(benign) if benign else None,
        "ambiguous_abstention_rate": sum(r["actual"] == "INSUFFICIENT_EVIDENCE" for r in ambiguous) / len(ambiguous) if ambiguous else None,
        "abstention_rate": sum(r["actual"] == "INSUFFICIENT_EVIDENCE" for r in rows) / len(rows) if rows else None,
    }


async def main():
    from app.services.analysis import analyze
    from app.config import settings
    if settings.llm_configured:
        raise RuntimeError("Fallback-only evaluation refuses configured live provider before any external request.")
    cases = [json.loads(line) for line in (ROOT / "data/synthetic_cases.jsonl").read_text().splitlines() if line]
    assert all(c["provenance"] == "synthetic" for c in cases)
    rows, baseline, durations = [], [], []
    quote_count = grounded_count = 0
    temporal = []
    for case in cases:
        start = time.perf_counter()
        result = await analyze(case["text"], consent_to_process=True, source_type="TEXT")
        value = result.model_dump(mode="json") if hasattr(result, "model_dump") else result
        durations.append((time.perf_counter() - start) * 1000)
        messages = {m["message_id"]: m["text"] for m in value["messages"]}
        for item in value["evidence"]:
            quote_count += 1
            source = messages.get(item["message_id"], "")
            grounded_count += bool(item["quote"] and source[item["char_start"]:item["char_end"]] == item["quote"])
        row = {"id": case["id"], "family": case["family"], "split": case["split"], "expected": case["label"], "actual": value["verdict"], "model_status": value["model_status"]}
        rows.append(row)
        baseline.append({**row, "actual": keyword_baseline(case["text"])})
        warning = value.get("first_warning_message_id")
        warning_turn = next((i + 1 for i, m in enumerate(value["messages"]) if m["message_id"] == warning), None)
        sensitive = case.get("sensitive_action_turn")
        if case["label"] == "HIGH_CONCERN" and sensitive is not None:
            temporal.append({"id": case["id"], "first_alert_turn": warning_turn, "labeled_sensitive_turn": sensitive,
                             "lead_turns": sensitive - warning_turn if warning_turn else None})
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(), "dataset_version": "1.0.0",
        "provenance": "synthetic", "family_count": len({c["family"] for c in cases}),
        "model_modes": dict(Counter(r["model_status"] for r in rows)),
        "methods": {
            "B0_keyword": {split: metrics([r for r in baseline if split == "all" or r["split"] == split]) for split in ("all", "development", "test")},
            "B1_single_pass_live_llm": {"status": "NOT_RUN", "reason": "No authorized live-provider evaluation performed."},
            "B2_grounded_rules_fallback": {split: metrics([r for r in rows if split == "all" or r["split"] == split]) for split in ("all", "development", "test")},
        },
        "grounding": {"quoted_items": quote_count, "exact_grounded_items": grounded_count, "precision": grounded_count / quote_count if quote_count else None},
        "latency_ms_local_rules": {"p50": sorted(durations)[len(durations) // 2], "p95": sorted(durations)[min(len(durations)-1, math.ceil(len(durations)*.95)-1)]},
        "temporal": temporal, "predictions": rows,
        "not_measured": ["Real-world performance", "Live AI latency and cost", "Sensitive-action amount exact-match dataset", "Live-LLM per-prefix lead time", "Independent human UX study"],
        "limitations": "72 authored synthetic cases from 18 correlated template families; 48 development/24 family-held-out cases. Rule-only timeline, not contextual model-prefix analysis. No real-world generalization or prevention guarantee. B1 and live hybrid not run. first_alert is first caution-or-high according to backend, not guaranteed first high-concern. This is an iterative regression rerun after initial aggregate outcomes were observed (preserved in results_initial.json), not a blind independent validation.",
    }
    if any(mode != "RULE_ONLY_FALLBACK" for mode in result["model_modes"]):
        raise RuntimeError("Expected isolated fallback benchmark; remove provider config before running.")
    target = ROOT / "evaluation"
    target.mkdir(exist_ok=True)
    (target / "results.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    lines = ["# Measured synthetic evaluation", "", f"Generated: {result['generated_at']}", "", "All cases are fictional. This is a local rules-only regression benchmark, not a live-AI accuracy claim.", "", "| Method / split | N | Precision high | Recall high | F1 high | Benign FPR | Ambiguous abstention |", "|---|---:|---:|---:|---:|---:|---:|"]
    for method in ("B0_keyword", "B2_grounded_rules_fallback"):
        for split, m in result["methods"][method].items():
            lines.append(f"| {method} / {split} | {m['count']} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['benign_false_positive_rate']:.3f} | {m['ambiguous_abstention_rate']:.3f} |")
    lines += ["", f"Exact quote grounding: {grounded_count}/{quote_count} validated quoted items.", "", f"Observed local rule latency p50={result['latency_ms_local_rules']['p50']:.2f} ms, p95={result['latency_ms_local_rules']['p95']:.2f} ms; not AI/provider/network latency.", "", "B1 single-pass live LLM: NOT RUN. Live AI temporal hybrid: NOT RUN.", "", "## Limitations", "", result["limitations"], "", "Missing metrics: " + "; ".join(result["not_measured"]) + ".", ""]
    (target / "metrics.md").write_text("\n".join(lines))
    print(json.dumps({"cases": len(rows), "grounding": result["grounding"], "heldout": result["methods"]["B2_grounded_rules_fallback"]["test"]}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
