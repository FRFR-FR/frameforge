#!/usr/bin/env python3
"""Apply explicit human visual decisions to the B-roll rights manifest."""
from pathlib import Path
import argparse
import csv
import json

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--episode-dir", required=True)
    args = parser.parse_args()
    root = Path(args.episode_dir).resolve()
    manifest_path = root / "asset-manifest-broll.csv"
    decision_path = root / "assets" / "visual-review-decisions.json"
    index_path = root / "output" / "broll_review" / "review_index.json"
    if not manifest_path.is_file() or not decision_path.is_file():
        raise SystemExit("Visual review blocked: manifest or explicit human decision file is missing.")

    payload = json.loads(decision_path.read_text(encoding="utf-8"))
    reviewer = str(payload.get("reviewer", "")).strip()
    reviewed_at = str(payload.get("reviewed_at", "")).strip()
    decisions = payload.get("decisions", [])
    if not reviewer or not reviewed_at or not isinstance(decisions, list):
        raise SystemExit("Visual review decision file must contain reviewer, reviewed_at and decisions[].")

    by_name = {}
    for decision in decisions:
        filename = str(decision.get("filename", "")).replace("\\", "/").strip()
        status = str(decision.get("status", "")).upper().strip()
        reason = str(decision.get("reason", "")).strip()
        usage = str(decision.get("usage_class", "subject_specific")).lower().replace("-", "_").strip()
        real_status = str(decision.get("ai_generated_status", "")).upper().strip()
        motion = decision.get("motion_verified", False)
        if not filename or status not in ("APPROVED", "REJECTED") or len(reason) < 20:
            raise SystemExit(f"Invalid visual decision for {filename or '<missing filename>'}: status and a reason of at least 20 characters are required.")
        if usage not in ("subject_specific", "context_only"):
            raise SystemExit(f"Invalid usage_class for {filename}: {usage}")
        if status == "APPROVED":
            if real_status != "REAL_FOOTAGE" or motion is not True:
                raise SystemExit(f"Approved clip {filename} must be confirmed as real moving footage by the human reviewer.")
            if usage == "context_only" and not any(
                phrase in reason.lower() for phrase in ("context only", "not evidence", "context footage")
            ):
                raise SystemExit(f"Context-only approval for {filename} must say it is context, not evidence.")
        if filename in by_name:
            raise SystemExit(f"Duplicate visual decision: {filename}")
        by_name[filename] = {"status": status, "reason": reason, "usage_class": usage}

    with manifest_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
        fields = list(rows[0].keys()) if rows else ["filename", "source_url", "creator", "license", "license_url", "search_query"]
    if not rows:
        raise SystemExit("Visual review blocked: manifest contains no acquired clips.")
    for extra in ("visual_review_status","visual_review_reason","visual_review_note","visual_review_type",
                  "visual_reviewer","visual_reviewed_at","ai_generated_check","motion_verified"):
        if extra not in fields:
            fields.append(extra)

    known = {row["filename"].replace("\\", "/") for row in rows}
    unknown = sorted(set(by_name) - known)
    if unknown:
        raise SystemExit("Decision file contains filenames not present in the acquired manifest: " + ", ".join(unknown[:5]))

    approved_subject = 0
    approved_context = 0
    approved_sections = set()
    for row in rows:
        filename = row["filename"].replace("\\", "/")
        decision = by_name.get(filename)
        if decision:
            row["visual_review_status"] = decision["status"]
            row["visual_review_reason"] = decision["reason"]
            row["visual_review_note"] = decision["reason"]
            row["visual_review_type"] = decision["usage_class"]
            row["visual_reviewer"] = reviewer
            row["visual_reviewed_at"] = reviewed_at
            if decision["status"] == "APPROVED":
                expected = "subject-specific" if decision["usage_class"] == "subject_specific" else "context-only"
                if row.get("relevance_level") != expected:
                    raise SystemExit(f"Decision usage_class does not match acquisition relevance for {filename}.")
                row["ai_generated_check"] = "PASS"
                row["motion_verified"] = "PASS"
                if expected == "subject-specific":
                    approved_subject += 1
                    approved_sections.add(row.get("section_id"))
                else:
                    approved_context += 1
            else:
                row["ai_generated_check"] = "REJECTED"
                row["motion_verified"] = "REJECTED"
        else:
            row["visual_review_status"] = "PENDING"
            row["visual_review_reason"] = ""
            row["visual_review_note"] = ""
            row["visual_review_type"] = ""
            row["visual_reviewer"] = ""
            row["visual_reviewed_at"] = ""
            row["ai_generated_check"] = "PENDING human visual verification"
            row["motion_verified"] = "PENDING"

    with manifest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    if index_path.is_file():
        index = json.loads(index_path.read_text(encoding="utf-8"))
        for item in index:
            filename = item.get("filename", "").replace("\\", "/")
            decision = by_name.get(filename)
            item["review_status"] = decision["status"] if decision else "PENDING visual review"
            item["review_reason"] = decision["reason"] if decision else ""
            item["reviewer"] = reviewer if decision else ""
            item["reviewed_at"] = reviewed_at if decision else ""
        index_path.write_text(json.dumps(index, indent=2), encoding="utf-8")

    report = {
        "status": "VISUAL_DECISIONS_APPLIED",
        "reviewer": reviewer,
        "reviewed_at": reviewed_at,
        "manifest_clips": len(rows),
        "approved_subject_specific_clips": approved_subject,
        "approved_context_only_clips": approved_context,
        "subject_specific_sections": len(approved_sections),
        "pending_clips": sum(row.get("visual_review_status") == "PENDING" for row in rows),
        "rejected_clips": sum(row.get("visual_review_status") == "REJECTED" for row in rows),
        "approval_rule": "Only human-approved real moving footage enters the edit; context-only footage remains labelled as context, never evidence."
    }
    (root / "output" / "visual_review_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    if approved_subject < 10 or len(approved_sections) < 8:
        raise SystemExit(f"Visual approval incomplete: {approved_subject} subject-specific clips across {len(approved_sections)} sections; at least 10 clips across 8 sections are required.")

if __name__ == "__main__":
    main()
