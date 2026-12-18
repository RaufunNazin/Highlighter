"""
Step 3: Generate highlight clip intervals for all 3 models and all 6 ablation configurations.

Reuses Step 2 cached per-subtitle transformer scores so every heuristic/ablation
configuration executes deterministically in milliseconds without re-running models.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils import analyze_excitement, convert_to_seconds, load_subtitles
from evaluation import (
    ABLATION_CONFIGS,
    ARTIFACTS_DIR,
    CACHE_DIR,
    CLIPS_DIR,
    MATCH_MANIFEST,
    MODEL_DISPLAY_NAMES,
    MODELS,
)


def _load_score_cache(match_id: str, model_key: str) -> dict:
    cpath = os.path.join(CACHE_DIR, f"{match_id}_{model_key}.json")
    if not os.path.exists(cpath):
        raise FileNotFoundError(
            f"Missing Step 2 cache file: {cpath}. Please run Step 2 first."
        )
    with open(cpath, "r", encoding="utf-8") as f:
        raw = json.load(f)

    parsed_scores = {
        int(k): v if "probs" in v else (v["excitement_score"], v["confidence"], v["raw_label"])
        for k, v in raw["scores"].items()
    }
    return {
        "scores": parsed_scores,
        "model_load_time": raw["model_load_time"],
        "analysis_time": raw["analysis_time"],
    }


def _export_clips_srt(clips_sec: list, full_match_subs: list, srt_path: str):
    """Write subtitle lines covered by predicted clip intervals into an SRT file for inspection."""
    lines = []
    seen = set()
    srt_idx = 1
    for cs, ce in clips_sec:
        for sub in full_match_subs:
            ss = convert_to_seconds(sub["start"])
            se = convert_to_seconds(sub["end"])
            if ss <= ce and se >= cs:
                key = (sub["start"], sub["end"], sub["text"])
                if key not in seen:
                    seen.add(key)
                    lines.append(f"{srt_idx}\n{sub['start']} --> {sub['end']}\n{sub['text']}\n")
                    srt_idx += 1
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def run_step3() -> dict:
    """Execute Step 3: generate clips for all (model, ablation_config, match) combinations."""
    os.makedirs(CLIPS_DIR, exist_ok=True)
    print("\n" + "=" * 70)
    print("STEP 3: Generating Highlight Clips (3 Models x 6 Ablation Configs)")
    print("=" * 70)

    # Load fastest throughput from Step 2 for normalized efficiency score consistency
    sys_metrics_path = os.path.join(ARTIFACTS_DIR, "step2_system_metrics.json")
    fastest_tp = 100.0
    if os.path.exists(sys_metrics_path):
        with open(sys_metrics_path, "r", encoding="utf-8") as f:
            fastest_tp = json.load(f).get("fastest_model_throughput", 100.0)

    subtitles_by_match = {
        m["match_id"]: load_subtitles(m["full_match_srt"]) for m in MATCH_MANIFEST
    }

    output = {
        "ablation_configs": [
            {"key": k, "label": lbl, "flags": flags} for k, lbl, flags in ABLATION_CONFIGS
        ],
        "results": {},
        "total_clip_counts_full": {},
    }

    for model_key in MODELS:
        output["results"][model_key] = {}
        full_clips_total = 0

        for cfg_key, cfg_label, cfg_flags in ABLATION_CONFIGS:
            output["results"][model_key][cfg_key] = {"label": cfg_label, "matches": {}}
            total_clips_cfg = 0
            total_raw_hits_cfg = 0

            for m in MATCH_MANIFEST:
                match_id = m["match_id"]
                subs = subtitles_by_match[match_id]
                cache = _load_score_cache(match_id, model_key)

                # Single unified convex formula across ALL ablation configs (mode='combined' keeps transformer active)
                merged_strs, run_metrics = analyze_excitement(
                    subs,
                    model_key=model_key,
                    fastest_model_throughput=fastest_tp,
                    mode="combined",
                    score_cache=cache,
                    ablation_config=cfg_flags,
                )

                clips = [
                    {
                        "start_srt": s,
                        "end_srt": e,
                        "start_sec": round(convert_to_seconds(s), 3),
                        "end_sec": round(convert_to_seconds(e), 3),
                        "duration_sec": round(convert_to_seconds(e) - convert_to_seconds(s), 3),
                    }
                    for s, e in merged_strs
                ]

                total_clips_cfg += len(clips)
                total_raw_hits_cfg += run_metrics["highlights_found"]

                if cfg_key == "full_highlighter":
                    full_clips_total += len(clips)
                    srt_out = os.path.join(CLIPS_DIR, f"{match_id}_{model_key}_full.srt")
                    _export_clips_srt([(c["start_sec"], c["end_sec"]) for c in clips], subs, srt_out)

                output["results"][model_key][cfg_key]["matches"][match_id] = {
                    "raw_hits": run_metrics["highlights_found"],
                    "clip_count": len(clips),
                    "avg_confidence": run_metrics["avg_confidence"],
                    "clips": clips,
                }

            output["results"][model_key][cfg_key]["total_clips"] = total_clips_cfg
            output["results"][model_key][cfg_key]["total_raw_hits"] = total_raw_hits_cfg

        output["total_clip_counts_full"][model_key] = full_clips_total
        print(
            f"  [OK] {MODEL_DISPLAY_NAMES[model_key]:7s} | Full Highlighter Total Clips: {full_clips_total:4d} | "
            f"All 6 ablation configs generated."
        )

    out_path = os.path.join(ARTIFACTS_DIR, "step3_clips.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print(f"\n  Saved Step 3 clip intervals -> {out_path}")
    return output


if __name__ == "__main__":
    run_step3()
