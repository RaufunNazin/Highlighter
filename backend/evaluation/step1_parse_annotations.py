"""
Step 1: Parse and validate manual .xlsx ground-truth event annotations.

Reads the three match annotation workbooks, decodes Excel time values into
seconds and HH:MM:SS timestamps, cross-checks them against each match's
full_match.srt timeline, and exports:
  - artifacts/step1_ground_truth.json
  - artifacts/table2_annotations.csv
  - artifacts/table2_annotations.md
"""

import csv
import datetime
import json
import os
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils import convert_to_seconds, load_subtitles
from evaluation import ARTIFACTS_DIR, MATCH_MANIFEST, format_seconds_hms


def excel_time_to_seconds(val) -> float:
    """Convert an openpyxl cell value (time, datetime, timedelta, float serial, or HH:MM:SS) to seconds."""
    if val is None:
        raise ValueError("Empty timestamp value in annotation sheet")
    if isinstance(val, datetime.timedelta):
        return val.total_seconds()
    if isinstance(val, datetime.datetime):
        return val.hour * 3600 + val.minute * 60 + val.second + val.microsecond / 1e6
    if isinstance(val, datetime.time):
        return val.hour * 3600 + val.minute * 60 + val.second + val.microsecond / 1e6
    if isinstance(val, (int, float)):
        # Excel stores time-of-day as fraction of a 24-hour day
        return float(val) * 86400.0
    if isinstance(val, str):
        cleaned = val.strip().replace(",", ".")
        parts = cleaned.split(":")
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
    raise ValueError(f"Unsupported Excel timestamp value: {val!r} ({type(val).__name__})")


def parse_annotation_workbook(xlsx_path: str):
    """Parse the 'Annotations' and 'Match info' sheets from a match annotation workbook."""
    if not os.path.exists(xlsx_path):
        raise FileNotFoundError(f"Annotation workbook not found: {xlsx_path}")

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    if "Annotations" not in wb.sheetnames:
        raise ValueError(f"'Annotations' sheet missing in {xlsx_path}")

    ws = wb["Annotations"]
    events = []

    # Find header row containing 'ID' and 'Video start'
    header_row_idx = None
    for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if row and row[0] and str(row[0]).strip().upper() == "ID":
            header_row_idx = idx
            break
    if header_row_idx is None:
        raise ValueError(f"Could not find header row in {xlsx_path}")

    for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
        if not row or not row[0]:
            continue
        event_id = str(row[0]).strip()
        event_category = str(row[1]).strip() if row[1] is not None else ""
        start_sec = round(excel_time_to_seconds(row[2]), 3)
        end_sec = round(excel_time_to_seconds(row[3]), 3)

        if end_sec <= start_sec:
            raise ValueError(
                f"Invalid event interval in {xlsx_path} ({event_id}): start={start_sec} >= end={end_sec}"
            )

        events.append(
            {
                "event_id": event_id,
                "event_category": event_category,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "duration_sec": round(end_sec - start_sec, 3),
                "start_hms": format_seconds_hms(start_sec),
                "end_hms": format_seconds_hms(end_sec),
            }
        )

    # Sort events chronologically by (start_sec, end_sec) while preserving original Event IDs
    events.sort(key=lambda e: (e["start_sec"], e["end_sec"]))

    # Validate there are no overlapping or duplicate ground-truth windows within a match
    for prev_ev, cur_ev in zip(events, events[1:]):
        if cur_ev["start_sec"] < prev_ev["end_sec"]:
            print(
                f"  [WARN] Overlapping GT events in {xlsx_path}: "
                f"{prev_ev['event_id']} ({prev_ev['start_hms']}-{prev_ev['end_hms']}) and "
                f"{cur_ev['event_id']} ({cur_ev['start_hms']}-{cur_ev['end_hms']})"
            )

    match_info = {}
    if "Match info" in wb.sheetnames:
        info_ws = wb["Match info"]
        for row in info_ws.iter_rows(min_row=3, values_only=True):
            if row and row[0] is not None and row[1] is not None:
                match_info[str(row[0]).strip()] = str(row[1]).strip()

    wb.close()
    return events, match_info


def run_step1() -> dict:
    """Execute Step 1: parse, validate, and export ground-truth annotations."""
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    print("\n" + "=" * 70)
    print("STEP 1: Parsing & Validating Ground-Truth .xlsx Annotations")
    print("=" * 70)

    ground_truth = {"matches": {}, "summary": {}}
    table2_rows = []
    category_counts = {}
    total_events = 0
    total_gt_duration = 0.0

    for m in MATCH_MANIFEST:
        match_id = m["match_id"]
        paper_match_id = m["paper_match_id"]
        events, match_info = parse_annotation_workbook(m["annotation_xlsx"])
        subtitles = load_subtitles(m["full_match_srt"])

        srt_start = convert_to_seconds(subtitles[0]["start"]) if subtitles else 0.0
        srt_end = convert_to_seconds(subtitles[-1]["end"]) if subtitles else 0.0

        # Attach nearby subtitle context and validate bounds
        for ev in events:
            if ev["start_sec"] < 0 or ev["end_sec"] > srt_end + 30.0:
                print(
                    f"  [WARN] {match_id} {ev['event_id']} ({ev['start_hms']}-{ev['end_hms']}) "
                    f"exceeds SRT end ({format_seconds_hms(srt_end)})"
                )
            nearby = []
            for s in subtitles:
                s_start = convert_to_seconds(s["start"])
                s_end = convert_to_seconds(s["end"])
                if s_start <= ev["end_sec"] + 5.0 and s_end >= ev["start_sec"] - 5.0:
                    nearby.append(s["text"].strip())
            ev["nearby_commentary"] = " | ".join(nearby[:4])

            cat = ev["event_category"]
            category_counts[cat] = category_counts.get(cat, 0) + 1
            total_gt_duration += ev["duration_sec"]

            table2_rows.append(
                {
                    "Match ID": paper_match_id,
                    "Match Key": match_id,
                    "Event ID": ev["event_id"],
                    "Event Category": cat,
                    "Start Time": ev["start_hms"],
                    "End Time": ev["end_hms"],
                    "Duration (s)": int(round(ev["duration_sec"])),
                }
            )

        total_events += len(events)
        match_gt_duration = sum(e["duration_sec"] for e in events)
        ground_truth["matches"][match_id] = {
            "paper_match_id": paper_match_id,
            "title": m["title"],
            "annotation_xlsx": m["annotation_xlsx"],
            "full_match_srt": m["full_match_srt"],
            "raw_footage_length": m["raw_footage_length"],
            "match_info": match_info,
            "subtitle_count": len(subtitles),
            "srt_start_sec": round(srt_start, 3),
            "srt_end_sec": round(srt_end, 3),
            "event_count": len(events),
            "total_annotated_duration_sec": round(match_gt_duration, 3),
            "events": events,
        }
        print(
            f"  [OK] {paper_match_id} ({match_id}): {len(events)} events, "
            f"{int(round(match_gt_duration))}s total annotated, {len(subtitles)} subtitles"
        )

    ground_truth["summary"] = {
        "total_matches": len(MATCH_MANIFEST),
        "total_events": total_events,
        "total_annotated_duration_sec": round(total_gt_duration, 3),
        "category_counts": dict(sorted(category_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
    }

    gt_json_path = os.path.join(ARTIFACTS_DIR, "step1_ground_truth.json")
    with open(gt_json_path, "w", encoding="utf-8") as f:
        json.dump(ground_truth, f, indent=2)

    # Export Table 2 CSV
    csv_path = os.path.join(ARTIFACTS_DIR, "table2_annotations.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["Match ID", "Event ID", "Event Category", "Start Time", "End Time", "Duration (s)"],
        )
        writer.writeheader()
        for r in table2_rows:
            writer.writerow({k: r[k] for k in writer.fieldnames})

    # Export Table 2 Markdown
    md_lines = [
        "### Table 2: Ground-Truth Event Annotation Table",
        "",
        "| Match ID | Event ID | Event Category | Start Time | End Time |",
        "| :--- | :--- | :--- | :---: | :---: |",
    ]
    for r in table2_rows:
        md_lines.append(
            f"| {r['Match ID']} | {r['Event ID']} | {r['Event Category']} | {r['Start Time']} | {r['End Time']} |"
        )
    md_path = os.path.join(ARTIFACTS_DIR, "table2_annotations.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    print(f"  Saved Step 1 artifacts -> {gt_json_path}")
    print(f"  Total annotated events: {total_events} ({int(round(total_gt_duration))}s total)")
    return ground_truth


if __name__ == "__main__":
    run_step1()
