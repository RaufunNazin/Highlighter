"""
Step 4: Event-level temporal matching & metric calculation against .xlsx annotations.

Compares every predicted highlight clip interval against the ground-truth event
intervals from Step 1 using 1-to-1 greedy maximum-overlap matching.
Computes both Micro-averaged and Macro-averaged Precision, Recall, and F1-Score,
runs a tolerance sweep (0s, 5s, 10s, 15s, 30s), and writes a per-event audit log.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils import analyze_excitement, calculate_ml_metrics, convert_to_seconds, load_subtitles
from evaluation import (
    ABLATION_CONFIGS,
    ARTIFACTS_DIR,
    CACHE_DIR,
    DEFAULT_TOLERANCE_SWEEP,
    MATCH_MANIFEST,
    MODEL_DISPLAY_NAMES,
    MODELS,
    format_seconds_hms,
)


def _edge_gap_sec(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    """Return true edge-to-edge gap distance in seconds (0.0 if intervals overlap)."""
    if a_start <= b_end and a_end >= b_start:
        return 0.0
    return round(min(abs(a_start - b_end), abs(b_start - a_end)), 2)


def _aggregate_matches(per_match_metrics: dict) -> dict:
    """Compute both Micro-averaged and Macro-averaged metrics across matches."""
    n = len(per_match_metrics)
    total_tp = sum(m["true_positives"] for m in per_match_metrics.values())
    total_fp = sum(m["false_positives"] for m in per_match_metrics.values())
    total_fn = sum(m["false_negatives"] for m in per_match_metrics.values())
    total_pred = total_tp + total_fp
    total_gt = total_tp + total_fn

    micro_p = total_tp / total_pred if total_pred > 0 else 0.0
    micro_r = total_tp / total_gt if total_gt > 0 else 0.0
    micro_f1 = (2 * micro_p * micro_r) / (micro_p + micro_r) if (micro_p + micro_r) > 0 else 0.0

    macro_p = sum(m["precision"] for m in per_match_metrics.values()) / n if n else 0.0
    macro_r = sum(m["recall"] for m in per_match_metrics.values()) / n if n else 0.0
    macro_f1 = sum(m["f1_score"] for m in per_match_metrics.values()) / n if n else 0.0

    return {
        "tp": total_tp,
        "fp": total_fp,
        "fn": total_fn,
        "total_pred_clips": total_pred,
        "total_gt_events": total_gt,
        "micro_precision": round(micro_p, 4),
        "micro_recall": round(micro_r, 4),
        "micro_f1": round(micro_f1, 4),
        "macro_precision": round(macro_p, 4),
        "macro_recall": round(macro_r, 4),
        "macro_f1": round(macro_f1, 4),
    }


def _nearest_clip_distance(gt_start: float, gt_end: float, clips: list):
    """Return (min_distance_sec, nearest_clip_dict) for a ground-truth event."""
    best_dist = None
    best_clip = None
    for c in clips:
        cs, ce = c["start_sec"], c["end_sec"]
        if cs <= gt_end and ce >= gt_start:
            dist = 0.0
        else:
            dist = min(abs(cs - gt_end), abs(gt_start - ce))
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_clip = c
    return (round(best_dist, 2) if best_dist is not None else None), best_clip


def evaluate_at_tolerance(gt_data: dict, clips_data: dict, tolerance_sec: float) -> dict:
    """Evaluate all 3 models x 6 ablation configs at a given boundary tolerance (seconds)."""
    eval_out = {"tolerance_sec": tolerance_sec, "models": {}}

    for model_key in MODELS:
        eval_out["models"][model_key] = {}
        for cfg_key, cfg_label, _ in ABLATION_CONFIGS:
            per_match = {}
            event_audit = {}

            for m in MATCH_MANIFEST:
                match_id = m["match_id"]
                gt_events = gt_data["matches"][match_id]["events"]
                gt_intervals = [(e["start_sec"], e["end_sec"]) for e in gt_events]

                pred_clips = clips_data["results"][model_key][cfg_key]["matches"][match_id]["clips"]
                pred_intervals = [(c["start_sec"], c["end_sec"]) for c in pred_clips]

                res = calculate_ml_metrics(
                    pred_intervals,
                    gt_intervals,
                    tolerance_sec=tolerance_sec,
                    min_overlap_ratio=0.0,
                )
                per_match[match_id] = {
                    "true_positives": res["true_positives"],
                    "false_positives": res["false_positives"],
                    "false_negatives": res["false_negatives"],
                    "pred_clips": len(pred_intervals),
                    "gt_events": len(gt_intervals),
                    "precision": res["precision"],
                    "recall": res["recall"],
                    "f1_score": res["f1_score"],
                }

                # Build per-event audit for full_highlighter
                if cfg_key == "full_highlighter":
                    matched_by_gt = {p["gt_idx"]: p for p in res["matched_pairs"]}
                    audit_rows = []
                    for g_idx, ev in enumerate(gt_events):
                        if g_idx in matched_by_gt:
                            mp = matched_by_gt[g_idx]
                            pclip = pred_clips[mp["pred_idx"]]
                            edge_dist = _edge_gap_sec(
                                pclip["start_sec"], pclip["end_sec"], ev["start_sec"], ev["end_sec"]
                            )
                            audit_rows.append(
                                {
                                    "event_id": ev["event_id"],
                                    "event_category": ev["event_category"],
                                    "gt_window": f"{ev['start_hms']}-{ev['end_hms']}",
                                    "status": "HIT (TP)",
                                    "matched_clip": (
                                        f"{format_seconds_hms(pclip['start_sec'])}-"
                                        f"{format_seconds_hms(pclip['end_sec'])}"
                                    ),
                                    "raw_overlap_sec": mp["raw_overlap_sec"],
                                    "nearest_dist_sec": edge_dist,
                                }
                            )
                        else:
                            dist, nclip = _nearest_clip_distance(ev["start_sec"], ev["end_sec"], pred_clips)
                            audit_rows.append(
                                {
                                    "event_id": ev["event_id"],
                                    "event_category": ev["event_category"],
                                    "gt_window": f"{ev['start_hms']}-{ev['end_hms']}",
                                    "status": "MISS (FN)",
                                    "matched_clip": (
                                        f"nearest: {format_seconds_hms(nclip['start_sec'])}-"
                                        f"{format_seconds_hms(nclip['end_sec'])}"
                                        if nclip
                                        else "none"
                                    ),
                                    "raw_overlap_sec": 0.0,
                                    "nearest_dist_sec": dist,
                                }
                            )
                    event_audit[match_id] = audit_rows

            agg = _aggregate_matches(per_match)
            eval_out["models"][model_key][cfg_key] = {
                "label": cfg_label,
                "aggregate": agg,
                "per_match": per_match,
                **({"event_audit": event_audit} if event_audit else {}),
            }

    return eval_out


def run_lomo_cv(gt_data: dict, tolerance_sec: float = 15.0) -> dict:
    """
    Leave-One-Match-Out Cross-Validation (LOMO-CV).

    For each model and each held-out match fold, tunes the decision threshold strictly
    on the remaining 2 training matches and evaluates on the unseen held-out match.
    """
    candidate_thresholds = [0.38, 0.40, 0.42, 0.43, 0.44, 0.46, 0.48]
    subtitles_by_match = {
        m["match_id"]: load_subtitles(m["full_match_srt"]) for m in MATCH_MANIFEST
    }
    full_flags = ABLATION_CONFIGS[0][2]
    match_ids = [m["match_id"] for m in MATCH_MANIFEST]

    lomo_results = {"tolerance_sec": tolerance_sec, "candidate_thresholds": candidate_thresholds, "models": {}}

    for model_key in MODELS:
        # Load cached Step 2 probabilities once per match
        caches = {}
        for mid in match_ids:
            cpath = os.path.join(CACHE_DIR, f"{mid}_{model_key}.json")
            with open(cpath, "r", encoding="utf-8") as f:
                raw = json.load(f)
            caches[mid] = {
                "scores": {
                    int(k): v if "probs" in v else (v["excitement_score"], v["confidence"], v["raw_label"])
                    for k, v in raw["scores"].items()
                },
                "model_load_time": raw["model_load_time"],
                "analysis_time": raw["analysis_time"],
            }

        # Pre-evaluate every (match, candidate_threshold) once
        eval_grid = {}
        for mid in match_ids:
            gt_intervals = [(e["start_sec"], e["end_sec"]) for e in gt_data["matches"][mid]["events"]]
            eval_grid[mid] = {}
            for th in candidate_thresholds:
                merged_strs, _ = analyze_excitement(
                    subtitles_by_match[mid],
                    model_key=model_key,
                    mode="combined",
                    score_cache=caches[mid],
                    ablation_config=full_flags,
                    threshold=th,
                )
                pred_intervals = [(convert_to_seconds(s), convert_to_seconds(e)) for s, e in merged_strs]
                eval_grid[mid][th] = calculate_ml_metrics(
                    pred_intervals, gt_intervals, tolerance_sec=tolerance_sec
                )

        folds = []
        per_match_heldout = {}
        for holdout_mid in match_ids:
            train_mids = [mid for mid in match_ids if mid != holdout_mid]
            best_th = candidate_thresholds[0]
            best_train_f1 = -1.0
            for th in candidate_thresholds:
                tr_tp = sum(eval_grid[tm][th]["true_positives"] for tm in train_mids)
                tr_fp = sum(eval_grid[tm][th]["false_positives"] for tm in train_mids)
                tr_fn = sum(eval_grid[tm][th]["false_negatives"] for tm in train_mids)
                tr_p = tr_tp / (tr_tp + tr_fp) if (tr_tp + tr_fp) else 0.0
                tr_r = tr_tp / (tr_tp + tr_fn) if (tr_tp + tr_fn) else 0.0
                tr_f1 = (2 * tr_p * tr_r) / (tr_p + tr_r) if (tr_p + tr_r) else 0.0
                if tr_f1 > best_train_f1:
                    best_train_f1 = tr_f1
                    best_th = th

            hr = eval_grid[holdout_mid][best_th]
            per_match_heldout[holdout_mid] = {
                "true_positives": hr["true_positives"],
                "false_positives": hr["false_positives"],
                "false_negatives": hr["false_negatives"],
                "precision": hr["precision"],
                "recall": hr["recall"],
                "f1_score": hr["f1_score"],
            }
            folds.append(
                {
                    "holdout_match": holdout_mid,
                    "selected_threshold": best_th,
                    "train_f1": round(best_train_f1, 4),
                    "heldout_tp": hr["true_positives"],
                    "heldout_fp": hr["false_positives"],
                    "heldout_fn": hr["false_negatives"],
                    "heldout_precision": hr["precision"],
                    "heldout_recall": hr["recall"],
                    "heldout_f1": hr["f1_score"],
                }
            )

        agg = _aggregate_matches(per_match_heldout)
        lomo_results["models"][model_key] = {
            "aggregate": agg,
            "folds": folds,
        }

    return lomo_results


def run_step4(primary_tolerance_sec: float = 15.0, tolerances: list = None) -> dict:
    """Execute Step 4: evaluate all configurations across the tolerance sweep + LOMO-CV."""
    print("\n" + "=" * 70)
    print(f"STEP 4: Event-Level Temporal Matching (Primary Tolerance = ±{primary_tolerance_sec:.0f}s)")
    print("=" * 70)

    gt_path = os.path.join(ARTIFACTS_DIR, "step1_ground_truth.json")
    clips_path = os.path.join(ARTIFACTS_DIR, "step3_clips.json")

    with open(gt_path, "r", encoding="utf-8") as f:
        gt_data = json.load(f)
    with open(clips_path, "r", encoding="utf-8") as f:
        clips_data = json.load(f)

    sweep_list = list(tolerances) if tolerances is not None else list(DEFAULT_TOLERANCE_SWEEP)
    if primary_tolerance_sec not in sweep_list:
        sweep_list.append(primary_tolerance_sec)
        sweep_list.sort()

    sweep_results = {}
    for tol in sweep_list:
        tol_key = f"{tol:g}s"
        sweep_results[tol_key] = evaluate_at_tolerance(gt_data, clips_data, tol)

        print(f"\n  [Tolerance ±{tol:g}s] Full Highlighter (Micro-averaged across 37 GT events):")
        for model_key in MODELS:
            agg = sweep_results[tol_key]["models"][model_key]["full_highlighter"]["aggregate"]
            print(
                f"    {MODEL_DISPLAY_NAMES[model_key]:7s}: TP={agg['tp']:2d}, FP={agg['fp']:3d}, FN={agg['fn']:2d} | "
                f"P={agg['micro_precision']:.4f}, R={agg['micro_recall']:.4f}, F1={agg['micro_f1']:.4f}"
            )

    print(f"\n  Running Leave-One-Match-Out Cross-Validation (LOMO-CV, ±{primary_tolerance_sec:g}s)...")
    lomo_cv = run_lomo_cv(gt_data, tolerance_sec=primary_tolerance_sec)
    for model_key in MODELS:
        agg = lomo_cv["models"][model_key]["aggregate"]
        print(
            f"    LOMO-CV {MODEL_DISPLAY_NAMES[model_key]:7s}: TP={agg['tp']:2d}, FP={agg['fp']:2d}, FN={agg['fn']:2d} | "
            f"P={agg['micro_precision']:.4f}, R={agg['micro_recall']:.4f}, F1={agg['micro_f1']:.4f}"
        )

    primary_key = f"{primary_tolerance_sec:g}s"
    metrics_payload = {
        "primary_tolerance_sec": primary_tolerance_sec,
        "primary_tolerance_key": primary_key,
        "tolerances_evaluated": sweep_list,
        "sweep": sweep_results,
        "lomo_cv": lomo_cv,
    }

    out_path = os.path.join(ARTIFACTS_DIR, "step4_metrics.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)

    print(f"\n  Saved Step 4 evaluation metrics -> {out_path}")
    return metrics_payload


if __name__ == "__main__":
    run_step4()
