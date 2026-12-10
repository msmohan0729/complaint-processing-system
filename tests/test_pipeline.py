"""Offline tests: run the workflow with fake LLM chains (no API key or network needed).

Run:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from langchain_core.runnables import RunnableLambda, RunnableParallel

from src.chains import WorkflowChains
from src.config import Settings
from src.loaders import list_documents
from src.schemas import (CaseExtraction, CaseStatus, CaseSummary, ComplaintCategory,
                         CustomerEmail, ProcessingStatus)
from src.validators import check_grounding
from src.workflow import CaseWorkflow, run_batch
from src.writers import OutputWriter

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def fake_settings(output_dir: Path) -> Settings:
    return Settings(google_api_key="test", model_name="fake", temperature=0, max_workers=2,
                    max_retries=1, max_input_chars=20000, company_name="TestCo",
                    data_dir=DATA_DIR, output_dir=output_dir, log_dir=output_dir / "logs",
                    log_level="INFO")


def fake_chains(email_body: str = "Dear Customer, we are reviewing your case.") -> WorkflowChains:
    extraction = CaseExtraction(
        customer_name="Test User", email=None, phone=None, product_or_service="TV",
        complaint_category=ComplaintCategory.BILLING, issue_description="Charged twice.",
        resolution_provided=None, is_complaint=True, escalation_required=False,
        supporting_document_available=True, case_status=CaseStatus.OPEN,
    )
    summary = CaseSummary(case_overview="o", key_issue="k", action_taken="a",
                          current_status="s", recommended_next_action="n", priority="Medium")
    return WorkflowChains(
        extraction=RunnableLambda(lambda _: extraction),
        generation=RunnableParallel(
            email=RunnableLambda(lambda _: CustomerEmail(subject="Re: your case", body=email_body)),
            summary=RunnableLambda(lambda _: summary),
        ),
    )


class WorkflowTests(unittest.TestCase):
    def test_batch_produces_outputs_and_isolates_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            workflow = CaseWorkflow(fake_chains(), fake_settings(out))
            writer = OutputWriter(out)
            paths = list_documents(DATA_DIR)
            results = run_batch(workflow, paths, max_workers=2, on_result=writer.save_result)
            writer.write_report(results)

            by_name = {r.source_file: r for r in results}
            self.assertEqual(by_name["corrupted_008.pdf"].status, ProcessingStatus.FAILED)
            succeeded = [r for r in results if r.status == ProcessingStatus.SUCCESS]
            self.assertEqual(len(succeeded), len(paths) - 1)

            self.assertTrue((out / "structured_data" / "complaint_001_pdf.json").exists())
            self.assertTrue((out / "customer_emails" / "complaint_004_docx.txt").exists())
            self.assertTrue((out / "case_summaries" / "complaint_003_txt.md").exists())

            with (out / "final_report.csv").open(encoding="utf-8-sig") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), len(paths))
            self.assertEqual([r["source_file"] for r in rows], [p.name for p in paths])

    def test_llm_exception_marks_document_failed(self):
        def boom(_):
            raise RuntimeError("simulated API outage")

        chains = fake_chains()
        chains = WorkflowChains(extraction=RunnableLambda(boom), generation=chains.generation)
        with tempfile.TemporaryDirectory() as tmp:
            result = CaseWorkflow(chains, fake_settings(Path(tmp))).process(
                DATA_DIR / "complaint_003.txt")
        self.assertEqual(result.status, ProcessingStatus.FAILED)
        self.assertIn("simulated API outage", result.error)


class GroundingTests(unittest.TestCase):
    SOURCE = "Refund of Rs 42,999 initiated. Contact priya@example.com, ref CMP-10231."

    def test_grounded_facts_pass(self):
        email = "We initiated a refund of Rs 42,999 for case CMP-10231."
        self.assertEqual(check_grounding(email, self.SOURCE), [])

    def test_invented_facts_are_flagged(self):
        email = "We will refund Rs 5,000 under ticket TKT-99999."
        warnings = check_grounding(email, self.SOURCE)
        self.assertTrue(any("Rs 5,000" in w for w in warnings))
        self.assertTrue(any("TKT-99999" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()


class RetryPolicyTests(unittest.TestCase):
    def test_permanent_errors_are_not_retried(self):
        from src.llm import _is_retryable
        gone = RuntimeError("Error calling model 'gemini-2.5-flash' (NOT_FOUND): 404 NOT_FOUND. "
                            "This model models/gemini-2.5-flash is no longer available to new users.")
        self.assertFalse(_is_retryable(gone))
        self.assertFalse(_is_retryable(RuntimeError("API key not valid. Please pass a valid API key.")))

    def test_rate_limits_are_retried(self):
        from src.llm import _is_retryable
        self.assertTrue(_is_retryable(RuntimeError("429 RESOURCE_EXHAUSTED. Quota exceeded")))
