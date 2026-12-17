# Evaluation Report

## Dataset Summary
- Total synthetic leads: 30 across 7 categories (Clearly Hot 5, Clearly Warm 5, Clearly Cold 5, Ambiguous 5, Duplicates/Repeats 3, Adversarial/Sensitive 4, Noisy/Hinglish 3).

## Metrics (v1.0.0 Baseline)
- Score Accuracy: 86.7% (26/30)
- Routing Accuracy: 86.7% (26/30)
- Hot-Lead Recall: 100.0% (8/8)
- Average Latency per Lead: ~0.14–0.28 ms
- Estimated Cost per Lead: $0.00

## Confusion Matrix
- Hot->Hot: 8
- Warm->Warm: 13, Warm->Hot: 1, Warm->Cold: 1
- Cold->Cold: 5, Cold->Warm: 1, Cold->Hot: 1

## 2-Variant Comparison
- Pre-fix rule (points >= 2 for Warm): Lower Warm recall because single-need inquiries without budget/timeline fell to Cold; ~0.28 ms; $0.00/lead.
- v1.0.0 (points >= 1 and qual.need for Warm): 86.7% score/routing accuracy, 100.0% Hot recall, $0.00/lead.

## Failure Analysis
- 4 mismatches occurred where keyword heuristics overlapped with non-buyer or ambiguous phrasing.
- Guardrail precedence (opt-out, sensitive, prompt injection) and Warm threshold tuning were added to protect Hot recall and safe routing.