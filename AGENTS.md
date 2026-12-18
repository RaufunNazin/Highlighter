---
description: Mandatory 5-table evaluation output format and leak-free evaluation guardrails for HighLighter
---

# HighLighter Evaluation & Reporting Rules

Whenever the user asks to modify the highlight detection pipeline, models, heuristics, or evaluation logic (e.g., `backend/app/utils.py`, `backend/evaluation/`) and requests updated outputs/results, follow this procedure strictly:

## 1. Re-Run Tests & Evaluation Pipeline
1. Run unit tests:
   `./backend/venv/bin/python -m unittest -v backend/tests/test_annotation_evaluation.py`
2. Re-run the `.xlsx` annotation-based evaluation pipeline:
   - If only heuristics, thresholds, merging, or metrics changed (reusing cached Step 2 predictions):
     `./backend/venv/bin/python backend/run_annotation_evaluation.py --step 3 && ./backend/venv/bin/python backend/run_annotation_evaluation.py --step 4 --tolerance 15 && ./backend/venv/bin/python backend/run_annotation_evaluation.py --step 5 --ablation-model bert`
   - If transformer checkpoints, preprocessing, or context windows changed:
     `./backend/venv/bin/python -u backend/run_annotation_evaluation.py --step all --force-inference --tolerance 15 --ablation-model bert`

## 2. Always Output All 5 Paper Tables in Your Response
Read the refreshed results from `backend/evaluation_report.md` and `backend/evaluation_results.json`, and include **all 5 tables** directly in your reply:

1. **Table 1 — Dataset Summary Table:** Video/Match, Source, Raw Footage Length, Annotated Events, Total Annotated Duration (s), and Subtitle Count.
2. **Table 2 — Ground-Truth Event Annotation Table:** Chronological `Match ID | Event ID | Event Category | Start Time | End Time` across all 37 annotated events.
3. **Table 3 — System-Level Performance Metrics:** `BERT`, `ALBERT`, and `RoBERTa` (`Model Checkpoint`, `Inference Latency (ms)`, `Total Clip Count`, `Decision Confidence`, `Cold Start Time (s)`, `Efficiency Score` using `utils.py` normalized `[0.0, 1.0]` formula).
4. **Table 4 — Detection Accuracy Metrics (Event-Level Temporal Overlap, ±15s Tolerance):** `Model | TP | FP | FN | Precision | Recall | F1-Score` for `BERT`, `ALBERT`, and `RoBERTa`, accompanied by **Table 4d (LOMO-CV)** held-out generalization results.
5. **Table 5 — Ablation Study (Primary Model, Unified Single-Formula):** All 7 configurations (`Full Highlighter`, `Without player-name heuristics`, `Without historical dictionary`, `Without prosodic cues`, `Without duration filter`, `Without temporal merging`, `Without all hybrid heuristics`) with `Clips | TP | FP | FN | Precision | Recall | F1-score`.

## 3. Methodology Guardrails
- **Ground Truth:** Always evaluate against the three manual `.xlsx` annotation workbooks (never the deprecated `official_highlights.srt` text-matching script `backend/evaluate_real_data.py`).
- **Models:** Evaluate the 3 distinct checkpoints (`bert`, `albert` via `bhadresh-savani/albert-base-v2-emotion`, and `roberta`). Never re-introduce broken `distilbert` or fall back `albert` to RoBERTa.
- **No Test-Set Leakage:** Never hardcode match-specific player rosters or ASR typos into core `backend/app/utils.py`. Keep scoring calibration unsupervised per match (`standardize_match_scores`) and use one unified convex formula and threshold across all ablations.
