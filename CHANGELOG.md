# Changelog & Enhancement Summary

This document records the enhancements, bug fixes, tests, documentation updates, and presentation deliverables added to the **AI Customer Complaint & Case Processing System** for the IIT Patna GenAI Development Program Final Evaluation (Project 1).

---

## Overview

All changes were designed to strengthen the project against the final evaluation rubric — specifically **Technical Depth**, **Error Handling**, **User Experience**, **Engineering Practices**, and **Demonstration Readiness** — while preserving full backward compatibility with the existing CLI workflow and committed `output/` artifacts.

| Area | Change | Files Affected |
|---|---|---|
| Schema Hardening | Enforced `CasePriority(str, Enum)` on `CaseSummary.priority` | `src/schemas.py`, `src/writers.py` |
| Anti-Hallucination | Extended deterministic grounding checks to management summaries | `src/validators.py`, `src/workflow.py` |
| Rate-Limit Resilience | Honored Gemini server-returned `retryDelay` on `429` responses | `src/llm.py` |
| Idempotent Batching | Added `--skip-existing` CLI flag & saved-output reloader | `main.py`, `src/writers.py`, `src/workflow.py` |
| User Experience (UI) | Built interactive Streamlit review & batch runner dashboard | `app.py` *(new)*, `requirements.txt` |
| Testing | Fixed `unittest` entry point placement; expanded suite from 6 to 11 tests | `tests/test_pipeline.py` |
| Docs & Presentation | Updated project docs and generated 14-slide college submission PPT | `README.md`, `../AI_Customer_Complaint_Processing_System_Presentation.pptx` |

---

## Detailed Changes

### 1. Strict `CasePriority` Enum (`src/schemas.py`, `src/writers.py`)
- **What changed:** Added `CasePriority(str, Enum)` with allowed values `Low`, `Medium`, `High`, and `Critical`, and changed `CaseSummary.priority` from plain `str` to `CasePriority`.
- **Why:** Previously `ComplaintCategory` and `CaseStatus` were strict Enums while `priority` was an unconstrained string. Locking `priority` to an Enum prevents invalid priority labels from entering `final_report.csv` or Markdown briefs.
- **Writer compatibility:** Updated `OutputWriter.save_result()` and `OutputWriter.write_report()` in `src/writers.py` to serialize `priority.value` cleanly.

### 2. Management Summary Grounding Validation (`src/validators.py`, `src/workflow.py`)
- **What changed:**
  - Parameterized `check_grounding(generated_text, source_text, target="email")` so warnings identify whether an unverified entity appeared in the `email` or `summary`.
  - Added `check_summary_grounding(summary, source_text)` to check `case_overview`, `key_issue`, and `action_taken` against the source document for unverified monetary amounts, emails, phone numbers, and reference IDs.
  - Wired `check_summary_grounding()` into `CaseWorkflow.process()` alongside existing extraction and email checks.
- **Why:** Previously only customer emails were audited post-generation. Validating management briefs ensures internal escalations also remain strictly grounded in source facts.

### 3. Server-Guided `retryDelay` on `429` Errors (`src/llm.py`)
- **What changed:**
  - Added `_parse_retry_delay(exc)` to extract Gemini's suggested retry wait time from both JSON payloads (`"retryDelay": "42s"`) and prose messages (`Please retry in 38.5s`).
  - Added `_WaitGeminiRetryDelay(wait_base)` for `tenacity`, which waits `server_delay + 1.0s` (capped at `90s`) whenever Gemini returns a retry delay, and falls back to `wait_exponential_jitter(initial=4, max=60)` for other transient errors.
- **Why:** Eliminates guesswork during Gemini free-tier `429 RESOURCE_EXHAUSTED` windows and implements one of the key items previously listed under *"What I'd do next"*.

### 4. Idempotent Batch Resume via `--skip-existing` (`main.py`, `src/writers.py`, `src/workflow.py`)
- **What changed:**
  - Added `--skip-existing` CLI argument to `main.py`.
  - Added `OutputWriter.load_existing_result(path)` to detect and reload complete previously saved artifacts (`structured_data/<stem>.json`, `customer_emails/<stem>.txt`, and `case_summaries/<stem>.md`) into a `ProcessingResult` (`duration_seconds=0.0`), falling back to reprocessing if any file is missing or malformed.
  - Updated `run_batch()` in `src/workflow.py` to accept an optional `existing_loader` callback so completed files skip LLM calls while remaining in exact input order for `final_report.csv`.
  - Updated the summary log in `main.py` to display reused counts (e.g., `7 succeeded (7 reused)`).
- **Why:** Prevents wasting API quota re-processing already-completed documents when adding new files or resuming after an interrupted batch run.

### 5. Interactive Streamlit Review & Batch Runner Dashboard (`app.py`, `requirements.txt`)
- **What changed:**
  - Created `app.py` at the project root using Streamlit and pandas.
  - Added `streamlit>=1.35` and `pandas>=2.0` to `requirements.txt`.
- **Key capabilities:**
  - **Works offline without an API key** to inspect existing results in `output/`: top-level KPI cards (total docs, succeeded, isolated failures, escalations, grounding warnings), interactive filters (status, priority, category), and filtered CSV download.
  - **Human-in-the-loop Case Inspector:** Tabbed view showing an **editable Customer Email Draft** (with Save to Disk & `.txt` download), rendered **Management Summary**, syntax-highlighted **Structured JSON**, and **Original Source Text**.
  - **Live Batch Controls (sidebar):** Upload new `.txt`/`.pdf`/`.docx` documents into `data/`, configure `MAX_WORKERS`, toggle `--skip-existing`, and run the live pipeline directly from the UI (with friendly error handling if `GOOGLE_API_KEY` is not yet set).

### 6. Unit Test Fixes & Expansion (`tests/test_pipeline.py`)
- **Bug fix:** Moved `if __name__ == "__main__": unittest.main()` to the bottom of `tests/test_pipeline.py` so `RetryPolicyTests` runs when invoking the script directly as well as via `unittest discover`.
- **New offline tests added (6 → 11 total tests):**
  1. `test_skip_existing_reuses_saved_outputs_without_calling_llm` — proves saved outputs are reloaded with zero LLM calls.
  2. `test_priority_enum_rejects_invalid_value` — proves `CasePriority` rejects arbitrary strings like `"Urgent"`.
  3. `test_summary_grounding_flags_invented_facts` — proves fabricated amounts/IDs in `CaseSummary` are flagged with `in summary:`.
  4. `test_parse_retry_delay_extracts_gemini_delays` — proves JSON and prose Gemini `retryDelay` extraction.
  5. `test_wait_policy_honors_server_delay_with_cap` — proves `_WaitGeminiRetryDelay` applies buffer, respects `max_wait`, and falls back properly.

### 7. Documentation & Submission Presentation
- Updated `README.md` to document `app.py`, `--skip-existing`, `CasePriority`, summary grounding checks, server-guided `retryDelay`, and revised next steps.
- Generated and visually verified the 14-slide submission deck at `../AI_Customer_Complaint_Processing_System_Presentation.pptx` (including a dedicated Streamlit Review Dashboard showcase slide, native PowerPoint charts, architecture diagrams, real output walkthroughs, and presenter notes on every slide).

---

## Verification Results

- **Unit tests:** `python -m unittest discover -s tests -t . -v` — **11 / 11 passed** in `0.41s` (offline, no API key required).
- **Backward compatibility:** Verified `OutputWriter.load_existing_result()` cleanly reloads all **7 / 7** committed outputs in `output/` (`complaint_001.pdf` through `enquiry_006.docx`).
- **UI import check:** Verified `app.py` imports cleanly without requiring `GOOGLE_API_KEY`.
- **Presentation QA:** Rendered all 14 slides to PNG via Microsoft PowerPoint and visually inspected every slide for alignment, spacing, and chart readability.

---

## Quick Usage Reference

```bash
# Run all 11 offline unit tests
python -m unittest discover -s tests -t . -v

# Launch the Streamlit review & batch runner dashboard
streamlit run app.py

# Run CLI batch processing (reusing already-generated outputs)
python main.py --skip-existing
```
