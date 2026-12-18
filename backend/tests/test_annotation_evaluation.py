import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils import (
    MODEL_REGISTRY,
    _normalize_score,
    _strip_accents,
    analyze_excitement,
    build_context_window,
    calculate_ml_metrics,
    convert_to_seconds,
    detect_proper_noun_callout,
    merge_overlapping_timestamps,
    standardize_match_scores,
)
from evaluation import MATCH_MANIFEST
from evaluation.step1_parse_annotations import parse_annotation_workbook
from evaluation.step4_evaluate_metrics import _edge_gap_sec


class TestAnnotationEvaluation(unittest.TestCase):
    def test_distinct_checkpoints_and_no_broken_distilbert(self):
        self.assertNotIn("distilbert", MODEL_REGISTRY)
        self.assertEqual(set(MODEL_REGISTRY.keys()), {"bert", "albert", "roberta"})
        ids = {MODEL_REGISTRY[k]["model_id"] for k in ("bert", "albert", "roberta")}
        self.assertEqual(len(ids), 3)
        self.assertEqual(MODEL_REGISTRY["albert"]["model_id"], "bhadresh-savani/albert-base-v2-emotion")
        self.assertEqual(MODEL_REGISTRY["albert"]["label_type"], "emotion6")

    def test_unicode_accent_stripping_and_context_window(self):
        self.assertEqual(_strip_accents("Mbappé & Modrić & Martínez"), "Mbappe & Modric & Martinez")
        subs = [
            {"start": "00:00:01,000", "end": "00:00:03,000", "text": "A breath."},
            {"start": "00:00:04,000", "end": "00:00:06,000", "text": "AND MESSI!"},
            {"start": "00:00:25,000", "end": "00:00:27,000", "text": "Much later."},
        ]
        self.assertEqual(build_context_window(subs, 1, max_gap_sec=4.0), "A breath. AND MESSI!")

    def test_dot_millisecond_and_flexible_hour_timestamps(self):
        self.assertAlmostEqual(convert_to_seconds("00:00:01.200"), 1.2)
        self.assertAlmostEqual(convert_to_seconds("00:00:01,200"), 1.2)
        self.assertAlmostEqual(convert_to_seconds("1:02:03.500"), 3723.5)

    def test_generic_proper_noun_callout_on_unseen_matches(self):
        # Works on completely unseen clubs/players without any hardcoded World Cup roster
        self.assertEqual(detect_proper_noun_callout("SALAH!"), 1.0)
        self.assertEqual(detect_proper_noun_callout("AND HAALAND!"), 1.0)
        self.assertEqual(detect_proper_noun_callout("Brilliant strike by Bellingham into the top corner"), 0.6)
        self.assertEqual(detect_proper_noun_callout("What a great goal in this final"), 0.0)

    def test_unsupervised_per_match_standardization(self):
        # Dense distribution (like ALBERT) vs sparse distribution (like BERT)
        dense = {i: 0.40 + 0.006 * i for i in range(100)}
        sparse = {i: (0.0 if i < 85 else 0.05 * (i - 84)) for i in range(100)}
        std_dense = standardize_match_scores(dense, q_low=0.80)
        std_sparse = standardize_match_scores(sparse, q_low=0.80)

        # Both map bottom 80% -> 0.0 and top element -> 1.0 identically (zero model-specific magic constants)
        self.assertEqual(std_dense[0], 0.0)
        self.assertEqual(std_sparse[0], 0.0)
        self.assertAlmostEqual(std_dense[99], 1.0, places=4)
        self.assertAlmostEqual(std_sparse[99], 1.0, places=4)
        self.assertAlmostEqual(std_dense[90], std_sparse[90], places=4)

    def test_multilabel_normalization(self):
        goemo_res = [
            {"label": "admiration", "score": 0.80},
            {"label": "excitement", "score": 0.15},
            {"label": "neutral", "score": 0.05},
        ]
        exc, conf = _normalize_score(goemo_res, "goemotions")
        self.assertAlmostEqual(exc, 0.15 + 0.25 * 0.80, places=4)
        self.assertAlmostEqual(conf, 0.80, places=4)

        alb = [{"label": "joy", "score": 0.80}, {"label": "surprise", "score": 0.10}, {"label": "anger", "score": 0.10}]
        exc_alb, conf_alb = _normalize_score(alb, "emotion6")
        self.assertAlmostEqual(exc_alb, 0.90, places=4)
        self.assertAlmostEqual(conf_alb, 0.80, places=4)

    def test_parse_all_three_xlsx_workbooks_chronological(self):
        expected_counts = {
            "match_01_france_argentina": 14,
            "match_02_argentina_netherlands": 12,
            "match_03_france_croatia": 11,
        }
        total = 0
        for m in MATCH_MANIFEST:
            events, _ = parse_annotation_workbook(m["annotation_xlsx"])
            self.assertEqual(len(events), expected_counts[m["match_id"]])
            starts = [ev["start_sec"] for ev in events]
            self.assertEqual(starts, sorted(starts), f"{m['match_id']} events must be chronological")
            for ev in events:
                self.assertGreater(ev["end_sec"], ev["start_sec"])
                self.assertEqual(len(ev["start_hms"]), 8)
            total += len(events)
        self.assertEqual(total, 37)

    def test_calculate_ml_metrics_and_edge_gap_consistency(self):
        preds = [(10.0, 15.0), (12.0, 18.0), (14.0, 20.0)]
        gts = [(11.0, 19.0)]
        res = calculate_ml_metrics(preds, gts, tolerance_sec=0.0)
        self.assertEqual(res["true_positives"], 1)
        self.assertEqual(res["false_positives"], 2)
        self.assertEqual(res["false_negatives"], 0)
        self.assertAlmostEqual(res["recall"], 1.0)

        # Clip 11s after GT matches at ±15s and _edge_gap_sec == 11.0 <= 15.0
        res_tol = calculate_ml_metrics([(31.0, 39.0)], [(10.0, 20.0)], tolerance_sec=15.0)
        self.assertEqual(res_tol["true_positives"], 1)
        self.assertEqual(_edge_gap_sec(31.0, 39.0, 10.0, 20.0), 11.0)
        self.assertEqual(_edge_gap_sec(15.0, 25.0, 10.0, 20.0), 0.0)

    def test_non_overlapping_clamped_padding_and_numeric_merge(self):
        # Numeric sorting handles non-zero-padded hours cleanly
        unsorted = [("00:02:00,000", "00:02:04,000"), ("0:01:00,000", "0:01:04,000")]
        merged = merge_overlapping_timestamps(unsorted, gap_tolerance_sec=20.0, min_duration_sec=2.5)
        self.assertEqual(merged[0][0], "0:01:00,000")

        # Clamped padding prevents overlap when temporal merging is disabled
        subs = [
            {"start": "00:01:00,000", "end": "00:01:03,000", "text": "GOAL BY SALAH!", "has_cheering": True},
            {"start": "00:01:05,000", "end": "00:01:08,000", "text": "WHAT A GOAL!", "has_cheering": True},
        ]
        cache = {
            "scores": {
                0: {"probs": {"excitement": 0.90, "neutral": 0.10}},
                1: {"probs": {"excitement": 0.90, "neutral": 0.10}},
            },
            "model_load_time": 0.5,
            "analysis_time": 0.1,
        }
        clips, metrics = analyze_excitement(
            subs,
            model_key="bert",
            mode="combined",
            score_cache=cache,
            ablation_config={"use_temporal_merging": False},
        )
        self.assertEqual(len(clips), 2)
        # Clip 2 padded start must be clamped to >= Clip 1 end (00:01:03,000)
        self.assertGreaterEqual(convert_to_seconds(clips[1][0]), convert_to_seconds(clips[0][1]))
        self.assertEqual(len(metrics["clip_scores"]), 2)

    def test_single_formula_all_seven_ablation_toggles(self):
        subs = [
            # idx 0: strong transformer + keyword + ALL-CAPS + player callout (4s)
            {"start": "00:00:10,000", "end": "00:00:14,000", "text": "GLORIOUS GOAL BY SALAH!", "has_cheering": True},
            # idx 1: merges with idx 0 (2s)
            {"start": "00:00:18,000", "end": "00:00:20,000", "text": "UNBELIEVABLE STRIKE!", "has_cheering": False},
            # idx 2: historical flashback (far from idx 0/1) -> penalized -0.40 when historical dict on
            {"start": "00:03:00,000", "end": "00:03:04,000", "text": "A goal like last week!", "has_cheering": False},
            # idx 3: short 1.5s clip -> dropped by 2.5s duration filter, kept when duration filter off
            {"start": "00:05:00,000", "end": "00:05:01,500", "text": "GREAT STOP!", "has_cheering": False},
        ]
        cache = {
            "scores": {
                0: {"probs": {"excitement": 0.85, "neutral": 0.15}},
                1: {"probs": {"excitement": 0.85, "neutral": 0.15}},
                2: {"probs": {"excitement": 0.80, "neutral": 0.20}},
                3: {"probs": {"excitement": 0.85, "neutral": 0.15}},
            },
            "model_load_time": 1.0,
            "analysis_time": 0.5,
        }

        # Full highlighter: idx 0+1 merged [00:00:10..00:00:20] -> padded [00:00:05..00:00:20]
        full_clips, _ = analyze_excitement(subs, model_key="bert", mode="combined", score_cache=cache)
        self.assertEqual(full_clips, [("00:00:05,000", "00:00:20,000")])

        # Without historical dict: idx 2 survives -> 2 clips
        no_hist, _ = analyze_excitement(
            subs, model_key="bert", mode="combined", score_cache=cache,
            ablation_config={"use_historical_dict": False},
        )
        self.assertEqual(len(no_hist), 2)

        # Without duration filter: idx 3 (1.5s) survives -> 2 clips
        no_dur, _ = analyze_excitement(
            subs, model_key="bert", mode="combined", score_cache=cache,
            ablation_config={"use_duration_filter": False},
        )
        self.assertEqual(len(no_dur), 2)

        # Without prosodic cues: still valid unified formula
        no_pros, _ = analyze_excitement(
            subs, model_key="bert", mode="combined", score_cache=cache,
            ablation_config={"use_prosodic_cues": False},
        )
        self.assertEqual(len(no_pros), 1)

        # Without all heuristics: pure convex formula reduces to s_emo >= 0.44 (all 4 raw hits >= 0.80)
        no_heur, _ = analyze_excitement(
            subs, model_key="bert", mode="combined", score_cache=cache,
            ablation_config={k: False for k in (
                "use_positive_keywords", "use_prosodic_cues", "use_player_names",
                "use_historical_dict", "use_timestamp_padding", "use_temporal_merging", "use_duration_filter"
            )},
        )
        self.assertEqual(len(no_heur), 4)

    def test_tier1_compound_masking_and_replay_cooldown(self):
        # 1. Compound non-event phrases ("goal kick", "two-goal lead") should not trigger HIGH_SIGNAL_KEYWORDS
        subs_compound = [
            {"start": "00:01:00,000", "end": "00:01:04,000", "text": "Goal kick given after a two-goal lead in the penalty box.", "has_cheering": False},
        ]
        cache_zero = {
            "scores": {0: {"probs": {"neutral": 1.0}}},
            "model_load_time": 0.1,
            "analysis_time": 0.1,
        }
        clips_c, _ = analyze_excitement(subs_compound, model_key="bert", mode="combined", score_cache=cache_zero)
        self.assertEqual(clips_c, [])

        # 2. Peak-dominance replay cooldown: weaker clip 35s after stronger clip is suppressed,
        # while a stronger or equal clip 35s later is preserved
        subs_replay = [
            {"start": "00:01:00,000", "end": "00:01:04,000", "text": "GLORIOUS GOAL BY SALAH!", "has_cheering": True},
            {"start": "00:01:40,000", "end": "00:01:44,000", "text": "A brilliant goal on replay.", "has_cheering": False},
        ]
        cache_rep = {
            "scores": {
                0: {"probs": {"excitement": 0.95, "neutral": 0.05}},
                1: {"probs": {"excitement": 0.55, "neutral": 0.45}},
            },
            "model_load_time": 0.1,
            "analysis_time": 0.1,
        }
        clips_cd, _ = analyze_excitement(
            subs_replay, model_key="bert", mode="combined", score_cache=cache_rep, replay_cooldown_sec=55.0
        )
        clips_no_cd, _ = analyze_excitement(
            subs_replay, model_key="bert", mode="combined", score_cache=cache_rep, replay_cooldown_sec=0.0
        )
        self.assertEqual(len(clips_no_cd), 2)
        self.assertEqual(len(clips_cd), 1)


if __name__ == "__main__":
    unittest.main()
