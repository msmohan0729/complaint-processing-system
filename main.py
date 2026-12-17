"""CLI entry point: batch-process every complaint document in the data folder.

Usage:
    python main.py                       # uses settings from .env
    python main.py --data data --workers 3 --output output
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

from src.chains import build_chains
from src.config import ConfigError, load_settings
from src.loaders import list_documents
from src.logger import setup_logging
from src.schemas import ProcessingStatus
from src.workflow import CaseWorkflow, run_batch
from src.writers import OutputWriter

logger = logging.getLogger("main")


def parse_args() -> argparse.Namespace:
    """Read the optional command-line overrides for the data folder, output folder, workers, and resume mode."""
    parser = argparse.ArgumentParser(description="AI Customer Complaint & Case Processing System")
    parser.add_argument("--data", help="Folder containing input documents (default: data/)")
    parser.add_argument("--output", help="Folder for generated outputs (default: output/)")
    parser.add_argument("--workers", type=int, help="Documents processed in parallel")
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Reuse already-generated outputs in output/ instead of re-calling the LLM",
    )
    return parser.parse_args()


def main() -> int:
    """Run the whole batch: load settings, process every document, write the report.

    Returns the process exit code: 0 if at least one document succeeded (or there was
    nothing to process), 1 if all failed, 2 for a configuration problem or a missing
    data folder.
    """
    args = parse_args()
    try:
        settings = load_settings(args.data, args.output, args.workers)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    setup_logging(settings.log_dir, settings.log_level)
    logger.info("Model=%s | workers=%d | data=%s", settings.model_name,
                settings.max_workers, settings.data_dir)

    try:
        paths = list_documents(settings.data_dir)
    except FileNotFoundError as exc:
        logger.error(str(exc))
        return 2
    if not paths:
        logger.warning("No supported documents (.txt, .pdf, .docx) found in %s", settings.data_dir)
        return 0
    logger.info("Found %d document(s) to process", len(paths))

    writer = OutputWriter(settings.output_dir)
    workflow = CaseWorkflow(build_chains(settings), settings)

    started = time.perf_counter()
    existing_loader = writer.load_existing_result if args.skip_existing else None
    results = run_batch(
        workflow,
        paths,
        settings.max_workers,
        on_result=writer.save_result,
        existing_loader=existing_loader,
    )
    report = writer.write_report(results)

    ok = sum(r.status == ProcessingStatus.SUCCESS for r in results)
    reused = sum(r.status == ProcessingStatus.SUCCESS and r.duration_seconds == 0.0 for r in results) if args.skip_existing else 0
    failed = len(results) - ok
    flagged = sum(bool(r.grounding_warnings) for r in results)
    reused_note = f" ({reused} reused)" if args.skip_existing else ""
    logger.info("Done in %.1fs: %d succeeded%s, %d failed, %d flagged for review. Report: %s",
                time.perf_counter() - started, ok, reused_note, failed, flagged, report)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
