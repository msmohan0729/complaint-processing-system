"""Per-document workflow orchestration and batch execution.

Document -> [1] Structured Extraction -> ([2] Customer Email || [3] Case Summary) -> outputs
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Optional

from .chains import WorkflowChains
from .config import Settings
from .loaders import DocumentLoadError, load_document, output_stem_for, source_fingerprint
from .schemas import CaseExtraction, ProcessingResult, ProcessingStatus
from .validators import check_extraction, check_grounding, check_summary_grounding

logger = logging.getLogger(__name__)


class CaseWorkflow:
    """Runs the full pipeline for one document: load, extract, write email and summary, check."""

    def __init__(self, chains: WorkflowChains, settings: Settings):
        self.chains = chains
        self.settings = settings

    def process(self, path: Path) -> ProcessingResult:
        """Run the full workflow for one file. Never raises: failures become FAILED results."""
        started = time.perf_counter()
        output_stem = output_stem_for(path)
        logger.info("[%s] started", path.name)

        try:
            document = load_document(path, self.settings.max_input_chars)
            fingerprint = source_fingerprint(path)
            logger.info("[%s] loaded %d characters", path.name, len(document.text))

            # Step 1: structured extraction
            extraction: CaseExtraction = self.chains.extraction.invoke({
                "file_name": document.file_name,
                "document_text": document.text,
            })
            logger.info("[%s] extracted: category=%s status=%s escalation=%s", path.name,
                        extraction.complaint_category.value, extraction.case_status.value,
                        extraction.escalation_required)

            # Steps 2 + 3 in parallel: email and internal summary
            generated = self.chains.generation.invoke({
                "extraction_json": extraction.model_dump_json(indent=2),
                "document_text": document.text,
                "company_name": self.settings.company_name,
            })
            email, summary = generated["email"], generated["summary"]
            logger.info("[%s] email and summary generated", path.name)

            warnings = check_extraction(extraction, document.text)
            warnings += check_grounding(email.body + "\n" + email.subject, document.text, target="email")
            warnings += check_summary_grounding(summary, document.text)
            for warning in warnings:
                logger.warning("[%s] grounding check: %s", path.name, warning)

            return ProcessingResult(
                source_file=path.name, output_stem=output_stem,
                status=ProcessingStatus.SUCCESS, extraction=extraction, email=email,
                summary=summary, grounding_warnings=warnings, source_sha256=fingerprint,
                duration_seconds=round(time.perf_counter() - started, 2),
            )

        except DocumentLoadError as exc:
            logger.error("[%s] file error: %s", path.name, exc)
            error = str(exc)
        except Exception as exc:  # LLM/API failures after retries are exhausted
            logger.exception("[%s] processing failed", path.name)
            error = f"{type(exc).__name__}: {exc}"

        return ProcessingResult(
            source_file=path.name, output_stem=output_stem, status=ProcessingStatus.FAILED,
            error=error[:500], duration_seconds=round(time.perf_counter() - started, 2),
        )


def run_batch(workflow: CaseWorkflow, paths: list[Path], max_workers: int,
              on_result: Optional[Callable[[ProcessingResult], None]] = None,
              existing_loader: Optional[Callable[[Path], Optional[ProcessingResult]]] = None,
              ) -> list[ProcessingResult]:
    """Process documents concurrently; results are returned in input order.

    If existing_loader is provided and returns a saved ProcessingResult for a path,
    that document is reused immediately without calling the LLM (--skip-existing).
    """
    results: dict[Path, ProcessingResult] = {}
    to_process: list[Path] = []

    for path in paths:
        reused = existing_loader(path) if existing_loader else None
        if reused is not None:
            logger.info("[%s] skipped (reusing existing output)", path.name)
            results[path] = reused
        else:
            to_process.append(path)

    if to_process:
        with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="worker") as pool:
            futures = {pool.submit(workflow.process, path): path for path in to_process}
            for future in as_completed(futures):
                result = future.result()
                results[futures[future]] = result
                if on_result:
                    on_result(result)
    return [results[path] for path in paths]
