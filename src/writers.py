"""Persist workflow results: JSON, emails, summaries and the consolidated CSV report."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from .schemas import ProcessingResult, ProcessingStatus

logger = logging.getLogger(__name__)

REPORT_COLUMNS = [
    "source_file", "processing_status", "customer_name", "email", "phone",
    "product_or_service", "complaint_category", "is_complaint", "escalation_required",
    "supporting_document_available", "case_status", "priority", "issue_description",
    "recommended_next_action", "grounding_warnings", "error", "duration_seconds",
]


class OutputWriter:
    """Writes each document's JSON, email and summary files, and the combined CSV report."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.structured_dir = output_dir / "structured_data"
        self.email_dir = output_dir / "customer_emails"
        self.summary_dir = output_dir / "case_summaries"
        for folder in (self.structured_dir, self.email_dir, self.summary_dir):
            folder.mkdir(parents=True, exist_ok=True)

    def save_result(self, result: ProcessingResult) -> None:
        """Write the per-document files for a successful result."""
        if result.status != ProcessingStatus.SUCCESS:
            return
        stem = result.output_stem

        structured = {
            "source_file": result.source_file,
            "extraction": result.extraction.model_dump(mode="json"),
            "grounding_warnings": result.grounding_warnings,
        }
        (self.structured_dir / f"{stem}.json").write_text(
            json.dumps(structured, indent=2, ensure_ascii=False), encoding="utf-8")

        email = result.email
        to_line = result.extraction.email or "(no email address on file)"
        (self.email_dir / f"{stem}.txt").write_text(
            f"To: {to_line}\nSubject: {email.subject}\n\n{email.body.strip()}\n", encoding="utf-8")

        s = result.summary
        summary_md = (
            f"# Case Summary: {result.source_file}\n\n"
            f"**Priority:** {s.priority}  \n"
            f"**Category:** {result.extraction.complaint_category.value}  \n"
            f"**Escalation required:** {self._yes_no(result.extraction.escalation_required)}\n\n"
            f"## Case Overview\n{s.case_overview}\n\n"
            f"## Key Issue\n{s.key_issue}\n\n"
            f"## Action Taken\n{s.action_taken}\n\n"
            f"## Current Status\n{s.current_status}\n\n"
            f"## Recommended Next Action\n{s.recommended_next_action}\n"
        )
        (self.summary_dir / f"{stem}.md").write_text(summary_md, encoding="utf-8")

    @staticmethod
    def _yes_no(value: bool) -> str:
        return "Yes" if value else "No"

    def write_report(self, results: list[ProcessingResult]) -> Path:
        """Write final_report.csv with one row per document, failures included, and return its path."""
        report_path = self.output_dir / "final_report.csv"
        # utf-8-sig adds a BOM so Excel opens the file as UTF-8 (otherwise ₹ and names get garbled).
        with report_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=REPORT_COLUMNS)
            writer.writeheader()
            for r in results:
                row = {
                    "source_file": r.source_file,
                    "processing_status": r.status.value,
                    "grounding_warnings": "; ".join(r.grounding_warnings),
                    "error": r.error or "",
                    "duration_seconds": r.duration_seconds,
                }
                if r.extraction:
                    e = r.extraction
                    row.update({
                        "customer_name": e.customer_name or "",
                        "email": e.email or "",
                        "phone": e.phone or "",
                        "product_or_service": e.product_or_service or "",
                        "complaint_category": e.complaint_category.value,
                        "is_complaint": self._yes_no(e.is_complaint),
                        "escalation_required": self._yes_no(e.escalation_required),
                        "supporting_document_available": self._yes_no(e.supporting_document_available),
                        "case_status": e.case_status.value,
                        "issue_description": e.issue_description,
                    })
                if r.summary:
                    row["priority"] = r.summary.priority
                    row["recommended_next_action"] = r.summary.recommended_next_action
                writer.writerow(row)
        logger.info("Consolidated report written to %s", report_path)
        return report_path
