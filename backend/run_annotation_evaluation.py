#!/usr/bin/env python3
"""
Step-by-step Annotation-Based Evaluation & Ablation Pipeline Runner.

Usage:
  # Run all 5 steps sequentially
  ./backend/venv/bin/python backend/run_annotation_evaluation.py

  # Run an individual step
  ./backend/venv/bin/python backend/run_annotation_evaluation.py --step 1
  ./backend/venv/bin/python backend/run_annotation_evaluation.py --step 2 --force-inference
  ./backend/venv/bin/python backend/run_annotation_evaluation.py --step 3
  ./backend/venv/bin/python backend/run_annotation_evaluation.py --step 4 --tolerance 15
  ./backend/venv/bin/python backend/run_annotation_evaluation.py --step 5 --ablation-model bert
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from evaluation.step1_parse_annotations import run_step1
from evaluation.step2_run_inference import run_step2
from evaluation.step3_generate_ablation_clips import run_step3
from evaluation.step4_evaluate_metrics import run_step4
from evaluation.step5_export_tables import run_step5


def main():
    parser = argparse.ArgumentParser(
        description="Step-by-step evaluation pipeline using .xlsx match annotations."
    )
    parser.add_argument(
        "--step",
        choices=["all", "1", "2", "3", "4", "5"],
        default="all",
        help="Run all steps sequentially or a single step (1-5).",
    )
    parser.add_argument(
        "--force-inference",
        action="store_true",
        help="Re-run transformer inference in Step 2 even if cached predictions exist.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=15.0,
        help="Primary temporal boundary tolerance in seconds for Step 4/5 (default: 15.0).",
    )
    parser.add_argument(
        "--ablation-model",
        choices=["bert", "albert", "roberta"],
        default="bert",
        help="Primary model reported in Table 5 ablation study (default: bert).",
    )
    args = parser.parse_args()

    if args.step in ("all", "1"):
        run_step1()
    if args.step in ("all", "2"):
        run_step2(force=args.force_inference)
    if args.step in ("all", "3"):
        run_step3()
    if args.step in ("all", "4"):
        run_step4(primary_tolerance_sec=args.tolerance)
    if args.step in ("all", "5"):
        run_step5(ablation_model=args.ablation_model)


if __name__ == "__main__":
    main()
