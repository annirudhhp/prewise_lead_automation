import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.agent import normalize_capture, qualify_lead_with_retry, score_and_route
from src.schemas import CaptureRequest


def main() -> None:
    dataset = json.loads((ROOT / "eval" / "dataset.json").read_text(encoding="utf-8"))
    results = []
    confusion = Counter()
    correct_score = 0
    correct_action = 0
    hot_total = 0
    hot_correct = 0

    start_all = time.perf_counter()
    for row in dataset:
        t0 = time.perf_counter()
        req = CaptureRequest(source=row["source"], data=row["data"])
        lead = normalize_capture(req)
        qual, _ = qualify_lead_with_retry(lead)
        score_res, _, _ = score_and_route(lead, qual)
        ms = round((time.perf_counter() - t0) * 1000, 3)

        pred_score = score_res.score.value
        pred_action = score_res.action
        exp_score = row["expected_score"]
        exp_action = row["expected_action"]

        confusion[(exp_score, pred_score)] += 1
        if pred_score == exp_score:
            correct_score += 1
        if pred_action == exp_action:
            correct_action += 1
        if exp_score == "Hot":
            hot_total += 1
            if pred_score == "Hot":
                hot_correct += 1

        results.append({
            "id": row["id"],
            "category": row["category"],
            "expected_score": exp_score,
            "predicted_score": pred_score,
            "expected_action": exp_action,
            "predicted_action": pred_action,
            "latency_ms": ms,
            "injection_detected": score_res.prompt_injection_detected,
        })

    total_ms = round((time.perf_counter() - start_all) * 1000, 2)
    n = len(dataset)
    summary = {
        "total_cases": n,
        "score_accuracy": round(correct_score / n, 3),
        "routing_accuracy": round(correct_action / n, 3),
        "hot_lead_recall": round(hot_correct / max(hot_total, 1), 3),
        "total_latency_ms": total_ms,
        "avg_latency_ms_per_lead": round(total_ms / n, 3),
        "estimated_cost_per_lead_usd": 0.0,
        "confusion_matrix": {f"{k[0]}->{k[1]}": v for k, v in sorted(confusion.items())},
        "results": results,
    }

    (ROOT / "eval" / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()