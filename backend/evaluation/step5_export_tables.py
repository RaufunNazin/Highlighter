"""
Step 5: Aggregate results and export publication-ready Tables 2, 3, 4, and 5.

Outputs:
  - backend/evaluation_report.md
  - backend/evaluation_results.json
  - backend/data/evaluation/artifacts/table3_system_metrics.csv
  - backend/data/evaluation/artifacts/table4_detection_accuracy.csv
  - backend/data/evaluation/artifacts/table5_ablation.csv
"""

import csv
import json
import os
import sys

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation import (
    ABLATION_CONFIGS,
    ARTIFACTS_DIR,
    BACKEND_DIR,
    MATCH_MANIFEST,
    MODEL_DISPLAY_NAMES,
    MODELS,
    PROJECT_ROOT,
)


def _style_sheet(ws, title: str, headers: list, rows: list, start_row: int = 1):
    """Write a titled, styled table block onto an openpyxl worksheet and return the next free row."""
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    zebra_fill = PatternFill(start_color="F2F6FA", end_color="F2F6FA", fill_type="solid")
    title_font = Font(name="Calibri", size=12, bold=True, color="1F4E78")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10)
    bold_font = Font(name="Calibri", size=10, bold=True)
    thin = Side(border_style="thin", color="D0D7DE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.cell(row=start_row, column=1, value=title).font = title_font
    hdr_row = start_row + 1
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=hdr_row, column=c_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[hdr_row].height = 22

    r_cur = hdr_row + 1
    for idx, row_vals in enumerate(rows):
        is_summary = bool(row_vals and str(row_vals[0]).strip() in ("Total", "Full Highlighter"))
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r_cur, column=c_idx, value=val)
            cell.font = bold_font if is_summary else body_font
            cell.border = border
            if idx % 2 == 1 and not is_summary:
                cell.fill = zebra_fill
            cell.alignment = Alignment(
                horizontal="left" if c_idx <= 2 and isinstance(val, str) else "center",
                vertical="center",
            )
        r_cur += 1

    # Auto-fit column widths based on content
    for c_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(c_idx)
        max_len = max(
            (len(str(ws.cell(row=r, column=c_idx).value or "")) for r in range(hdr_row, r_cur)),
            default=10,
        )
        ws.column_dimensions[col_letter].width = max(
            ws.column_dimensions[col_letter].width or 0,
            min(52, max(12, max_len + 4)),
        )

    return r_cur + 2


def _export_excel_workbook(
    gt_data: dict,
    sys_data: dict,
    metrics_data: dict,
    table3: dict,
    table4: list,
    table5: list,
    ablation_model: str,
    primary_tol: float,
    xlsx_path: str,
):
    """Export all 5 paper tables (+ LOMO-CV, tolerance sweep, and per-match breakdowns) to .xlsx."""
    wb = openpyxl.Workbook()

    # Sheet 1: Table 1 - Dataset Summary
    ws1 = wb.active
    ws1.title = "Table 1 - Dataset Summary"
    t1_headers = [
        "Match ID", "Video", "Source", "Raw Footage Length",
        "Subtitles", "Annotated Events", "Total Annotated Duration (s)",
    ]
    t1_rows = []
    total_subs = 0
    for m in MATCH_MANIFEST:
        md = gt_data["matches"][m["match_id"]]
        total_subs += md["subtitle_count"]
        t1_rows.append([
            m["paper_match_id"],
            m["title"],
            "FIFA (Official YouTube channel)",
            m["raw_footage_length"],
            md["subtitle_count"],
            md["event_count"],
            int(round(md["total_annotated_duration_sec"])),
        ])
    t1_rows.append([
        "Total",
        "3 Full-Length Matches",
        "FIFA Official Broadcasts",
        "6h 56' 35\"",
        total_subs,
        gt_data["summary"]["total_events"],
        int(round(gt_data["summary"]["total_annotated_duration_sec"])),
    ])
    _style_sheet(ws1, "Table 1: Evaluation Dataset Summary", t1_headers, t1_rows)
    ws1.freeze_panes = "A3"

    # Sheet 2: Table 2 - Ground-Truth Annotations
    ws2 = wb.create_sheet("Table 2 - Annotations")
    t2_headers = ["Match ID", "Event ID", "Event Category", "Start Time", "End Time", "Duration (s)"]
    t2_rows = []
    for m in MATCH_MANIFEST:
        for ev in gt_data["matches"][m["match_id"]]["events"]:
            t2_rows.append([
                m["paper_match_id"],
                ev["event_id"],
                ev["event_category"],
                ev["start_hms"],
                ev["end_hms"],
                int(round(ev["duration_sec"])),
            ])
    _style_sheet(ws2, "Table 2: Ground-Truth Event Annotation Table (Chronological, 37 Events)", t2_headers, t2_rows)
    ws2.freeze_panes = "A3"

    # Sheet 3: Table 3 - System Metrics
    ws3 = wb.create_sheet("Table 3 - System Metrics")
    t3_headers = ["Metric", "BERT", "ALBERT", "RoBERTa"]
    t3_rows = [
        ["Model Checkpoint", table3["bert"]["model_id"], table3["albert"]["model_id"], table3["roberta"]["model_id"]],
        ["Execution Device", table3["bert"]["device"], table3["albert"]["device"], table3["roberta"]["device"]],
        ["Inference Latency (ms)", round(table3["bert"]["inference_latency_ms"], 2), round(table3["albert"]["inference_latency_ms"], 2), round(table3["roberta"]["inference_latency_ms"], 2)],
        ["Throughput (subtitles/s)", round(table3["bert"]["throughput_subs_per_sec"], 2), round(table3["albert"]["throughput_subs_per_sec"], 2), round(table3["roberta"]["throughput_subs_per_sec"], 2)],
        ["Total Clip Count", table3["bert"]["total_clip_count"], table3["albert"]["total_clip_count"], table3["roberta"]["total_clip_count"]],
        ["Decision Confidence", round(table3["bert"]["decision_confidence"], 3), round(table3["albert"]["decision_confidence"], 3), round(table3["roberta"]["decision_confidence"], 3)],
        ["Cold Start Time (s)", round(table3["bert"]["cold_start_time_sec"], 2), round(table3["albert"]["cold_start_time_sec"], 2), round(table3["roberta"]["cold_start_time_sec"], 2)],
        ["Efficiency Score (utils.py)", round(table3["bert"]["efficiency_score"], 4), round(table3["albert"]["efficiency_score"], 4), round(table3["roberta"]["efficiency_score"], 4)],
    ]
    _style_sheet(ws3, "Table 3: System-Level Performance Metrics (BERT, ALBERT, RoBERTa)", t3_headers, t3_rows)
    ws3.freeze_panes = "A3"

    # Sheet 4: Table 4 - Detection Accuracy + LOMO-CV + Per-Match + Tolerance Sweep
    ws4 = wb.create_sheet("Table 4 - Detection Accuracy")
    t4_headers = ["Model", "TP", "FP", "FN", "Precision", "Recall", "F1-Score"]
    t4_rows = [
        [r["model"], r["tp"], r["fp"], r["fn"], round(r["precision"], 4), round(r["recall"], 4), round(r["f1_score"], 4)]
        for r in table4
    ]
    next_r = _style_sheet(
        ws4,
        f"Table 4: Detection Accuracy Metrics (Event-Level Temporal Overlap, ±{primary_tol:g}s Tolerance, 37 GT Events)",
        t4_headers,
        t4_rows,
        start_row=1,
    )

    lomo_cv = metrics_data.get("lomo_cv")
    if lomo_cv:
        lomo_headers = ["Model", "Held-Out TP", "Held-Out FP", "Held-Out FN", "Precision", "Recall", "F1-Score", "Fold Thresholds"]
        lomo_rows = []
        for mk in MODELS:
            lm = lomo_cv["models"][mk]
            agg = lm["aggregate"]
            fths = ", ".join(f"{f['selected_threshold']:.2f}" for f in lm["folds"])
            lomo_rows.append([
                MODEL_DISPLAY_NAMES[mk], agg["tp"], agg["fp"], agg["fn"],
                round(agg["micro_precision"], 4), round(agg["micro_recall"], 4), round(agg["micro_f1"], 4), f"[{fths}]",
            ])
        next_r = _style_sheet(
            ws4,
            f"Table 4d: Leave-One-Match-Out Cross-Validation (LOMO-CV, ±{primary_tol:g}s Tolerance)",
            lomo_headers,
            lomo_rows,
            start_row=next_r,
        )

    primary_eval = metrics_data["sweep"][metrics_data["primary_tolerance_key"]]
    pm_headers = ["Match", "Model", "Clips", "GT Events", "TP", "FP", "FN", "Precision", "Recall", "F1-Score"]
    pm_rows = []
    for m in MATCH_MANIFEST:
        mid = m["match_id"]
        for mk in MODELS:
            pm = primary_eval["models"][mk]["full_highlighter"]["per_match"][mid]
            pm_rows.append([
                m["paper_match_id"], MODEL_DISPLAY_NAMES[mk], pm["pred_clips"], pm["gt_events"],
                pm["true_positives"], pm["false_positives"], pm["false_negatives"],
                round(pm["precision"], 4), round(pm["recall"], 4), round(pm["f1_score"], 4),
            ])
    next_r = _style_sheet(
        ws4,
        f"Table 4c: Per-Match Breakdown (Full Highlighter, ±{primary_tol:g}s Tolerance)",
        pm_headers,
        pm_rows,
        start_row=next_r,
    )

    sw_headers = ["Tolerance", "Model", "TP", "FP", "FN", "Precision", "Recall", "F1-Score"]
    sw_rows = []
    for tol in metrics_data["tolerances_evaluated"]:
        tkey = f"{tol:g}s"
        for mk in MODELS:
            agg = metrics_data["sweep"][tkey]["models"][mk]["full_highlighter"]["aggregate"]
            sw_rows.append([
                f"±{tol:g}s", MODEL_DISPLAY_NAMES[mk], agg["tp"], agg["fp"], agg["fn"],
                round(agg["micro_precision"], 4), round(agg["micro_recall"], 4), round(agg["micro_f1"], 4),
            ])
    _style_sheet(ws4, "Table 4b: Temporal Tolerance Sensitivity Sweep (Full Highlighter)", sw_headers, sw_rows, start_row=next_r)

    # Sheet 5: Table 5 - Ablation Study (Primary Model + All 3 Models)
    ws5 = wb.create_sheet("Table 5 - Ablation Study")
    t5_headers = ["Configuration", "Clips", "TP", "FP", "FN", "Precision", "Recall", "F1-score"]
    t5_rows = [
        [r["configuration"], r["clip_count"], r["tp"], r["fp"], r["fn"], round(r["precision"], 4), round(r["recall"], 4), round(r["f1_score"], 4)]
        for r in table5
    ]
    next_r5 = _style_sheet(
        ws5,
        f"Table 5: Ablation Study ({MODEL_DISPLAY_NAMES[ablation_model]}, Unified Single-Formula, ±{primary_tol:g}s Tolerance)",
        t5_headers,
        t5_rows,
        start_row=1,
    )

    t5b_headers = ["Model", "Configuration", "Clips", "TP", "FP", "FN", "Precision", "Recall", "F1-score"]
    t5b_rows = []
    for mk in MODELS:
        for cfg_key, cfg_label, _ in ABLATION_CONFIGS:
            agg = primary_eval["models"][mk][cfg_key]["aggregate"]
            t5b_rows.append([
                MODEL_DISPLAY_NAMES[mk], cfg_label, agg["total_pred_clips"],
                agg["tp"], agg["fp"], agg["fn"],
                round(agg["micro_precision"], 4), round(agg["micro_recall"], 4), round(agg["micro_f1"], 4),
            ])
    _style_sheet(ws5, f"Table 5b: Ablation Comparison Across All 3 Models (±{primary_tol:g}s Tolerance)", t5b_headers, t5b_rows, start_row=next_r5)
    ws5.freeze_panes = "A3"

    wb.save(xlsx_path)


def run_step5(ablation_model: str = "bert") -> dict:
    """Execute Step 5: compile final tables into Markdown, JSON, and CSV files."""
    print("\n" + "=" * 70)
    print(f"STEP 5: Exporting Final Paper Tables (Ablation Model = {ablation_model.upper()})")
    print("=" * 70)

    with open(os.path.join(ARTIFACTS_DIR, "step1_ground_truth.json"), "r", encoding="utf-8") as f:
        gt_data = json.load(f)
    with open(os.path.join(ARTIFACTS_DIR, "step2_system_metrics.json"), "r", encoding="utf-8") as f:
        sys_data = json.load(f)
    with open(os.path.join(ARTIFACTS_DIR, "step3_clips.json"), "r", encoding="utf-8") as f:
        clips_data = json.load(f)
    with open(os.path.join(ARTIFACTS_DIR, "step4_metrics.json"), "r", encoding="utf-8") as f:
        metrics_data = json.load(f)

    primary_key = metrics_data["primary_tolerance_key"]
    primary_tol = metrics_data["primary_tolerance_sec"]
    primary_eval = metrics_data["sweep"][primary_key]

    # ----- Table 3: System-level performance metrics -----
    table3 = {}
    for mk in MODELS:
        m = sys_data["models"][mk]
        table3[mk] = {
            "display_name": MODEL_DISPLAY_NAMES[mk],
            "model_id": m["model_id"],
            "device": m.get("device", "cpu"),
            "inference_latency_ms": m["inference_latency_ms"],
            "total_clip_count": clips_data["total_clip_counts_full"][mk],
            "decision_confidence": round(m["decision_confidence"], 3),
            "cold_start_time_sec": m["cold_start_time_sec"],
            "throughput_subs_per_sec": m["throughput_subs_per_sec"],
            "speed_ratio": m["speed_ratio"],
            "efficiency_score": round(m["efficiency_score"], 4),
        }

    # Export Table 3 CSV
    t3_csv = os.path.join(ARTIFACTS_DIR, "table3_system_metrics.csv")
    with open(t3_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Metric", "BERT", "ALBERT", "RoBERTa"])
        w.writerow(["Model ID", table3["bert"]["model_id"], table3["albert"]["model_id"], table3["roberta"]["model_id"]])
        w.writerow(["Inference Latency (ms)", f"{table3['bert']['inference_latency_ms']:.2f}", f"{table3['albert']['inference_latency_ms']:.2f}", f"{table3['roberta']['inference_latency_ms']:.2f}"])
        w.writerow(["Total Clip Count", table3["bert"]["total_clip_count"], table3["albert"]["total_clip_count"], table3["roberta"]["total_clip_count"]])
        w.writerow(["Decision Confidence", f"{table3['bert']['decision_confidence']:.3f}", f"{table3['albert']['decision_confidence']:.3f}", f"{table3['roberta']['decision_confidence']:.3f}"])
        w.writerow(["Cold Start Time (s)", f"{table3['bert']['cold_start_time_sec']:.2f}", f"{table3['albert']['cold_start_time_sec']:.2f}", f"{table3['roberta']['cold_start_time_sec']:.2f}"])
        w.writerow(["Efficiency Score", f"{table3['bert']['efficiency_score']:.4f}", f"{table3['albert']['efficiency_score']:.4f}", f"{table3['roberta']['efficiency_score']:.4f}"])

    # ----- Table 4: Detection accuracy metrics -----
    table4 = []
    for mk in MODELS:
        agg = primary_eval["models"][mk]["full_highlighter"]["aggregate"]
        table4.append(
            {
                "model_key": mk,
                "model": MODEL_DISPLAY_NAMES[mk],
                "tp": agg["tp"],
                "fp": agg["fp"],
                "fn": agg["fn"],
                "precision": agg["micro_precision"],
                "recall": agg["micro_recall"],
                "f1_score": agg["micro_f1"],
                "macro_precision": agg["macro_precision"],
                "macro_recall": agg["macro_recall"],
                "macro_f1": agg["macro_f1"],
            }
        )

    t4_csv = os.path.join(ARTIFACTS_DIR, "table4_detection_accuracy.csv")
    with open(t4_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Model", "TP", "FP", "FN", "Precision", "Recall", "F1-Score"])
        for r in table4:
            w.writerow([r["model"], r["tp"], r["fp"], r["fn"], f"{r['precision']:.4f}", f"{r['recall']:.4f}", f"{r['f1_score']:.4f}"])

    # ----- Table 5: Ablation study -----
    table5 = []
    for cfg_key, cfg_label, _ in ABLATION_CONFIGS:
        agg = primary_eval["models"][ablation_model][cfg_key]["aggregate"]
        table5.append(
            {
                "config_key": cfg_key,
                "configuration": cfg_label,
                "tp": agg["tp"],
                "fp": agg["fp"],
                "fn": agg["fn"],
                "clip_count": agg["total_pred_clips"],
                "precision": agg["micro_precision"],
                "recall": agg["micro_recall"],
                "f1_score": agg["micro_f1"],
            }
        )

    t5_csv = os.path.join(ARTIFACTS_DIR, "table5_ablation.csv")
    with open(t5_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Configuration", "Clips", "TP", "FP", "FN", "Precision", "Recall", "F1-score"])
        for r in table5:
            w.writerow([r["configuration"], r["clip_count"], r["tp"], r["fp"], r["fn"], f"{r['precision']:.4f}", f"{r['recall']:.4f}", f"{r['f1_score']:.4f}"])

    # ----- Render comprehensive Markdown Report -----
    md = []
    md.append("# Annotation-Based Evaluation & Ablation Report")
    md.append("")
    md.append("## Dataset & Ground-Truth Summary")
    md.append(f"- **Total Matches:** {gt_data['summary']['total_matches']}")
    md.append(f"- **Total Annotated Events:** {gt_data['summary']['total_events']}")
    md.append(f"- **Total Annotated Duration:** {int(round(gt_data['summary']['total_annotated_duration_sec']))}s")
    md.append(f"- **Primary Temporal Matching Rule:** 1-to-1 greedy maximum-overlap matching with ±{primary_tol:g}s boundary tolerance (Micro-averaged across all 37 events)")
    md.append(f"- **Efficiency Score Formula:** `utils.py` normalized `[0.0, 1.0]` (`Decision Confidence × min(1.0, Throughput / Fastest Throughput)` where fastest throughput = `{sys_data['fastest_model_throughput']:.2f}` subtitles/s)")
    md.append("")

    # Table 2
    md.append("## Table 2: Ground-Truth Event Annotation Table")
    md.append("")
    md.append("| Match ID | Event ID | Event Category | Start Time | End Time |")
    md.append("| :--- | :--- | :--- | :---: | :---: |")
    for m in MATCH_MANIFEST:
        mdata = gt_data["matches"][m["match_id"]]
        for ev in mdata["events"]:
            md.append(
                f"| {m['paper_match_id']} | {ev['event_id']} | {ev['event_category']} | {ev['start_hms']} | {ev['end_hms']} |"
            )
    md.append("")

    # Table 3
    md.append("## Table 3: System-Level Performance Metrics (BERT, ALBERT, RoBERTa)")
    md.append("")
    md.append("| Metric | BERT | ALBERT | RoBERTa |")
    md.append("| :--- | :---: | :---: | :---: |")
    md.append(f"| Model Checkpoint | `{table3['bert']['model_id']}` | `{table3['albert']['model_id']}` | `{table3['roberta']['model_id']}` |")
    md.append(f"| Execution Device | `{table3['bert']['device']}` | `{table3['albert']['device']}` | `{table3['roberta']['device']}` |")
    md.append(f"| Inference Latency (ms) | {table3['bert']['inference_latency_ms']:.2f} | {table3['albert']['inference_latency_ms']:.2f} | {table3['roberta']['inference_latency_ms']:.2f} |")
    md.append(f"| Throughput (subtitles/s) | {table3['bert']['throughput_subs_per_sec']:.2f} | {table3['albert']['throughput_subs_per_sec']:.2f} | {table3['roberta']['throughput_subs_per_sec']:.2f} |")
    md.append(f"| Total Clip Count | {table3['bert']['total_clip_count']} | {table3['albert']['total_clip_count']} | {table3['roberta']['total_clip_count']} |")
    md.append(f"| Decision Confidence | {table3['bert']['decision_confidence']:.3f} | {table3['albert']['decision_confidence']:.3f} | {table3['roberta']['decision_confidence']:.3f} |")
    md.append(f"| Cold Start Time (s) | {table3['bert']['cold_start_time_sec']:.2f} | {table3['albert']['cold_start_time_sec']:.2f} | {table3['roberta']['cold_start_time_sec']:.2f} |")
    md.append(f"| Efficiency Score | {table3['bert']['efficiency_score']:.4f} | {table3['albert']['efficiency_score']:.4f} | {table3['roberta']['efficiency_score']:.4f} |")
    md.append("")

    # Table 4
    md.append(f"## Table 4: Detection Accuracy Metrics (Event-Level Temporal Overlap, ±{primary_tol:g}s Tolerance)")
    md.append("")
    md.append("| Model | TP | FP | FN | Precision | Recall | F1-Score |")
    md.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in table4:
        md.append(
            f"| {r['model']} | {r['tp']} | {r['fp']} | {r['fn']} | {r['precision']:.4f} | {r['recall']:.4f} | {r['f1_score']:.4f} |"
        )
    md.append("")

    # Tolerance Sensitivity Table
    md.append("### Table 4b: Temporal Tolerance Sensitivity Sweep (Full Highlighter, Micro-Averaged)")
    md.append("")
    md.append("| Tolerance | Model | TP | FP | FN | Precision | Recall | F1-Score |")
    md.append("| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for tol in metrics_data["tolerances_evaluated"]:
        tkey = f"{tol:g}s"
        for mk in MODELS:
            agg = metrics_data["sweep"][tkey]["models"][mk]["full_highlighter"]["aggregate"]
            md.append(
                f"| ±{tol:g}s | {MODEL_DISPLAY_NAMES[mk]} | {agg['tp']} | {agg['fp']} | {agg['fn']} | "
                f"{agg['micro_precision']:.4f} | {agg['micro_recall']:.4f} | {agg['micro_f1']:.4f} |"
            )
    md.append("")

    # Per-match breakdown at primary tolerance
    md.append(f"### Table 4c: Per-Match Breakdown (Full Highlighter, ±{primary_tol:g}s Tolerance)")
    md.append("")
    md.append("| Match | Model | Clips | GT Events | TP | FP | FN | Precision | Recall | F1-Score |")
    md.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for m in MATCH_MANIFEST:
        mid = m["match_id"]
        for mk in MODELS:
            pm = primary_eval["models"][mk]["full_highlighter"]["per_match"][mid]
            md.append(
                f"| {m['paper_match_id']} | {MODEL_DISPLAY_NAMES[mk]} | {pm['pred_clips']} | {pm['gt_events']} | "
                f"{pm['true_positives']} | {pm['false_positives']} | {pm['false_negatives']} | "
                f"{pm['precision']:.4f} | {pm['recall']:.4f} | {pm['f1_score']:.4f} |"
            )
    md.append("")

    # Table 4d: Leave-One-Match-Out Cross-Validation (LOMO-CV)
    lomo_cv = metrics_data.get("lomo_cv")
    if lomo_cv:
        md.append(f"### Table 4d: Leave-One-Match-Out Cross-Validation (LOMO-CV, ±{primary_tol:g}s Tolerance)")
        md.append("")
        md.append("| Model | Held-Out TP | Held-Out FP | Held-Out FN | Precision | Recall | F1-Score | Fold Thresholds |")
        md.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
        for mk in MODELS:
            lm = lomo_cv["models"][mk]
            agg = lm["aggregate"]
            fths = ", ".join(f"{f['selected_threshold']:.2f}" for f in lm["folds"])
            md.append(
                f"| {MODEL_DISPLAY_NAMES[mk]} | {agg['tp']} | {agg['fp']} | {agg['fn']} | "
                f"{agg['micro_precision']:.4f} | {agg['micro_recall']:.4f} | {agg['micro_f1']:.4f} | [{fths}] |"
            )
        md.append("")

    # Table 5: Ablation Study
    md.append(f"## Table 5: Ablation Study ({MODEL_DISPLAY_NAMES[ablation_model]}, ±{primary_tol:g}s Tolerance)")
    md.append("")
    md.append("| Configuration | Clips | TP | FP | FN | Precision | Recall | F1-score |")
    md.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in table5:
        md.append(
            f"| {r['configuration']} | {r['clip_count']} | {r['tp']} | {r['fp']} | {r['fn']} | "
            f"{r['precision']:.4f} | {r['recall']:.4f} | {r['f1_score']:.4f} |"
        )
    md.append("")

    # Ablation for all 3 models at primary tolerance
    md.append(f"### Table 5b: Ablation Comparison Across All 3 Models (±{primary_tol:g}s Tolerance)")
    md.append("")
    md.append("| Model | Configuration | Clips | TP | FP | FN | Precision | Recall | F1-score |")
    md.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for mk in MODELS:
        for cfg_key, cfg_label, _ in ABLATION_CONFIGS:
            agg = primary_eval["models"][mk][cfg_key]["aggregate"]
            md.append(
                f"| {MODEL_DISPLAY_NAMES[mk]} | {cfg_label} | {agg['total_pred_clips']} | "
                f"{agg['tp']} | {agg['fp']} | {agg['fn']} | "
                f"{agg['micro_precision']:.4f} | {agg['micro_recall']:.4f} | {agg['micro_f1']:.4f} |"
            )
    md.append("")

    # Per-Event Audit Log for primary ablation model
    md.append(f"## Per-Event Audit Log ({MODEL_DISPLAY_NAMES[ablation_model]} Full Highlighter, ±{primary_tol:g}s Tolerance)")
    md.append("")
    for m in MATCH_MANIFEST:
        mid = m["match_id"]
        md.append(f"### {m['paper_match_id']}: {m['title']}")
        md.append("")
        md.append("| Event | Category | Ground Truth | Status | Matched / Nearest Clip | Raw Overlap (s) | Nearest Dist (s) |")
        md.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: |")
        for row in primary_eval["models"][ablation_model]["full_highlighter"]["event_audit"][mid]:
            md.append(
                f"| {row['event_id']} | {row['event_category']} | {row['gt_window']} | {row['status']} | "
                f"{row['matched_clip']} | {row['raw_overlap_sec']} | {row['nearest_dist_sec']} |"
            )
        md.append("")

    report_path = os.path.join(BACKEND_DIR, "evaluation_report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    final_json = {
        "primary_tolerance_sec": primary_tol,
        "ablation_model": ablation_model,
        "table2_summary": gt_data["summary"],
        "table3_system_metrics": table3,
        "table4_detection_accuracy": table4,
        "table4d_lomo_cv": lomo_cv,
        "table5_ablation": table5,
    }
    json_path = os.path.join(BACKEND_DIR, "evaluation_results.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(final_json, f, indent=2)

    xlsx_path = os.path.join(PROJECT_ROOT, "HighLighter_Evaluation_Tables.xlsx")
    _export_excel_workbook(
        gt_data=gt_data,
        sys_data=sys_data,
        metrics_data=metrics_data,
        table3=table3,
        table4=table4,
        table5=table5,
        ablation_model=ablation_model,
        primary_tol=primary_tol,
        xlsx_path=xlsx_path,
    )

    print(f"  Saved Markdown report -> {report_path}")
    print(f"  Saved JSON results    -> {json_path}")
    print(f"  Saved Excel workbook  -> {xlsx_path}")
    print(f"  Saved CSV tables      -> {ARTIFACTS_DIR}")
    return final_json


if __name__ == "__main__":
    run_step5()
