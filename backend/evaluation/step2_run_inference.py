"""
Step 2: Run transformer inference across all 3 matches for BERT, ALBERT, and RoBERTa.

Measures genuine cold-start model load time, per-subtitle inference latency (ms),
throughput (subtitles/s), decision confidence, and normalized efficiency score
(using utils.py's [0.0, 1.0] formula), while caching every subtitle's raw label,
excitement score, and confidence so Steps 3-5 run deterministically in < 1 second.
"""

import gc
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transformers import pipeline

from app.utils import (
    MODEL_REGISTRY,
    _extract_label_probs,
    _normalize_score,
    build_context_window,
    convert_to_seconds,
    load_subtitles,
)
from evaluation import ARTIFACTS_DIR, CACHE_DIR, MATCH_MANIFEST, MODEL_DISPLAY_NAMES, MODELS

CACHE_VERSION = "v3_multilabel_ctx3_puretime"


def _cache_path(match_id: str, model_key: str) -> str:
    return os.path.join(CACHE_DIR, f"{match_id}_{model_key}.json")


def run_single_match_inference(match_entry: dict, model_key: str, force: bool = False) -> dict:
    """Run fresh cold-start inference for one (match, model) pair, or load from cache."""
    match_id = match_entry["match_id"]
    cpath = _cache_path(match_id, model_key)
    model_info = MODEL_REGISTRY[model_key]

    if not force and os.path.exists(cpath):
        with open(cpath, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("model_id") == model_info["model_id"] and cached.get("cache_version") == CACHE_VERSION:
            print(f"  [CACHE HIT] {model_key.upper()} on {match_id} ({cached['model_id']}, {CACHE_VERSION})")
            return cached
        else:
            print(
                f"  [CACHE STALE] {model_key.upper()} version/checkpoint changed; re-running..."
            )

    subtitles = load_subtitles(match_entry["full_match_srt"])

    # Pre-build context windows OUTSIDE the model inference timer so Latency reflects pure model forward time
    sub_times = [(convert_to_seconds(s["start"]), convert_to_seconds(s["end"])) for s in subtitles]
    work_items = [
        (i, build_context_window(subtitles, i, _times_sec=sub_times))
        for i, sub in enumerate(subtitles)
        if sub["text"].strip()
    ]

    gc.collect()
    print(f"  [RUN] Loading {model_info['name']} ({model_info['model_id']}) for {match_id}...")
    t_load0 = time.perf_counter()
    clf = pipeline(
        model_info["task"],
        model=model_info["model_id"],
        truncation=True,
        max_length=512,
        top_k=None,
    )
    model_load_time = time.perf_counter() - t_load0
    device_name = str(getattr(clf, "device", "cpu"))
    print(
        f"        Loaded in {model_load_time:.3f}s (device={device_name}). "
        f"Running pure inference on {len(work_items)} subtitles..."
    )

    raw_outputs = []
    t_inf0 = time.perf_counter()
    for idx_pos, (sub_idx, ctx_text) in enumerate(work_items, start=1):
        raw_outputs.append((sub_idx, clf(ctx_text)))
        if idx_pos % 500 == 0:
            print(f"        {idx_pos}/{len(work_items)} subtitles processed...")
    analysis_time = time.perf_counter() - t_inf0

    # Release pipeline memory cleanly before next cold start
    del clf
    gc.collect()

    scores = {}
    confidences = []
    for sub_idx, raw_res in raw_outputs:
        probs, top_lbl, top_conf = _extract_label_probs(raw_res)
        exc_score, conf = _normalize_score(raw_res, model_info["label_type"])
        scores[str(sub_idx)] = {
            "excitement_score": round(float(exc_score), 6),
            "confidence": round(float(conf), 6),
            "raw_label": top_lbl,
            "probs": {k: round(float(v), 5) for k, v in probs.items()},
        }
        confidences.append(float(conf))

    processed = len(work_items)
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    throughput = processed / max(0.1, analysis_time)
    latency_ms = (analysis_time / max(1, processed)) * 1000.0

    payload = {
        "cache_version": CACHE_VERSION,
        "device": device_name,
        "match_id": match_id,
        "model_key": model_key,
        "model_name": model_info["name"],
        "model_id": model_info["model_id"],
        "label_type": model_info["label_type"],
        "total_subtitles": processed,
        "model_load_time": round(model_load_time, 4),
        "analysis_time": round(analysis_time, 4),
        "latency_ms": round(latency_ms, 4),
        "throughput": round(throughput, 4),
        "avg_confidence": round(avg_conf, 6),
        "scores": scores,
    }

    with open(cpath, "w", encoding="utf-8") as f:
        json.dump(payload, f)

    print(
        f"        Done: {processed} subs in {analysis_time:.2f}s | "
        f"Latency={latency_ms:.2f}ms | Throughput={throughput:.2f}/s | AvgConf={avg_conf:.4f}"
    )
    return payload


def run_step2(force: bool = False) -> dict:
    """Execute Step 2: run inference for BERT, ALBERT, RoBERTa across all 3 matches."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    print("\n" + "=" * 70)
    print("STEP 2: Running Transformer Inference & System Benchmarking")
    print("=" * 70)

    per_model_runs = {m: [] for m in MODELS}

    for model_key in MODELS:
        print(f"\n--- Model: {MODEL_DISPLAY_NAMES[model_key]} ({MODEL_REGISTRY[model_key]['model_id']}) ---")
        for match_entry in MATCH_MANIFEST:
            run_data = run_single_match_inference(match_entry, model_key, force=force)
            per_model_runs[model_key].append(run_data)

    # Aggregate system-level metrics across all 3 matches
    system_metrics = {"models": {}, "per_match": {}}
    throughputs = {}

    for model_key in MODELS:
        runs = per_model_runs[model_key]
        total_subs = sum(r["total_subtitles"] for r in runs)
        total_analysis_time = sum(r["analysis_time"] for r in runs)
        avg_cold_start = sum(r["model_load_time"] for r in runs) / len(runs)
        weighted_conf = (
            sum(r["avg_confidence"] * r["total_subtitles"] for r in runs) / max(1, total_subs)
        )
        overall_throughput = total_subs / max(0.1, total_analysis_time)
        overall_latency_ms = (total_analysis_time / max(1, total_subs)) * 1000.0
        throughputs[model_key] = overall_throughput

        system_metrics["per_match"][model_key] = [
            {
                "match_id": r["match_id"],
                "total_subtitles": r["total_subtitles"],
                "model_load_time": r["model_load_time"],
                "analysis_time": r["analysis_time"],
                "latency_ms": r["latency_ms"],
                "throughput": r["throughput"],
                "avg_confidence": r["avg_confidence"],
            }
            for r in runs
        ]

        system_metrics["models"][model_key] = {
            "display_name": MODEL_DISPLAY_NAMES[model_key],
            "model_name": MODEL_REGISTRY[model_key]["name"],
            "model_id": MODEL_REGISTRY[model_key]["model_id"],
            "device": runs[0].get("device", "cpu") if runs else "cpu",
            "total_subtitles": total_subs,
            "total_analysis_time_sec": round(total_analysis_time, 3),
            "inference_latency_ms": round(overall_latency_ms, 2),
            "throughput_subs_per_sec": round(overall_throughput, 2),
            "decision_confidence": round(weighted_conf, 4),
            "cold_start_time_sec": round(avg_cold_start, 2),
        }

    # Apply utils.py normalized Efficiency Score: avg_confidence * min(1.0, throughput / fastest_model_throughput)
    fastest_throughput = max(throughputs.values()) if throughputs else 100.0
    system_metrics["fastest_model_throughput"] = round(fastest_throughput, 4)

    for model_key in MODELS:
        mdata = system_metrics["models"][model_key]
        tp = throughputs[model_key]
        conf = mdata["decision_confidence"]

        speed_ratio = min(1.0, tp / max(0.1, fastest_throughput))
        eff_normalized = conf * speed_ratio

        # Also record default-reference (100.0 subs/s) score for reference
        speed_ratio_100 = min(1.0, tp / 100.0)
        eff_ref100 = conf * speed_ratio_100

        mdata["speed_ratio"] = round(speed_ratio, 4)
        mdata["efficiency_score"] = round(eff_normalized, 4)
        mdata["efficiency_score_ref100"] = round(eff_ref100, 4)

    out_path = os.path.join(ARTIFACTS_DIR, "step2_system_metrics.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(system_metrics, f, indent=2)

    print(f"\n  Saved Step 2 system metrics -> {out_path}")
    return system_metrics


if __name__ == "__main__":
    run_step2()
