# AI Customer Complaint & Case Processing System

GenAI Development Program (IIT Patna), Final Evaluation, **Project 1: AI-Powered Document Processing & Business Workflow**

A batch LLM workflow that reads customer complaint documents (`.txt`, `.pdf`, `.docx`) from a local folder. For each document it:
1. **extracts structured case data** that is checked against a Pydantic schema,
2. **writes a professional customer response email**,
3. **writes an internal management case summary**.

It then combines the results into a single CSV report.

I picked complaint handling because it's a very "real" use case: the input is messy and comes in every format, but the output has to be consistent and, above all, must not make things up. A reply that promises a refund nobody approved is worse than no reply at all, so a lot of this project is about keeping the model honest.

---

## Problem Statement
Support teams get complaints in many formats: emailed forms, call-log transcripts, PDFs and Word documents. Reading each one, recording the details, writing a reply and briefing management takes a lot of manual work and isn't done the same way every time. The goal is to automate this with an LLM while keeping the output **structured, grounded in the source document and auditable**.

## Solution Overview
- **Ingestion:** every supported file in `data/` is found and its text extracted. Unsupported, corrupt or empty files are logged and skipped without stopping the run.
- **Three separate LLM tasks** run for each document (not one big prompt):

  | # | Task | Input | Output (Pydantic model) |
  |---|------|-------|-------------------------|
  | 1 | Structured extraction | document text | `CaseExtraction` |
  | 2 | Customer email | extraction + document | `CustomerEmail` |
  | 3 | Management summary | extraction + document | `CaseSummary` |

- **Orchestration:** task 1 runs first. Tasks 2 and 3 depend only on its output, so they run **in parallel** (LangChain `RunnableParallel`). Several documents are also processed at the same time (`ThreadPoolExecutor`, controlled by `MAX_WORKERS`).
- **Grounding guardrail:** after generation, a deterministic check flags any amount, email address, phone number or reference ID in the email **or management summary** that does **not** appear in the source document. Flags go to the log and the CSV.
- **Reliability:** temporary errors are retried. On a `429`, the app waits as long as Gemini asks (`retryDelay`); otherwise it uses exponential backoff. Permanent errors (`404`, invalid API key) fail straight away. Every retry is logged. A document that still fails is marked `FAILED` in the report; the batch continues.
- **Resuming a batch (`--skip-existing`):** re-running a batch can reuse already-generated outputs in `output/` without spending API quota on completed documents. A document whose content has changed since its last run is processed again.
- **Review UI (`app.py`):** an optional Streamlit dashboard lets reviewers filter `final_report.csv`, inspect source text, structured JSON, management briefs, and edit/download email drafts, which are re-checked against the source as they are edited (works offline on existing `output/`, or runs live batches when `GOOGLE_API_KEY` is configured).

## Architecture

```mermaid
flowchart TD
    A[data/ folder<br/>.txt .pdf .docx] --> B[loaders.py<br/>discover + extract text]
    B -->|corrupt / empty / unsupported| X[logged + FAILED row]
    B --> C[LLM Task 1: Structured Extraction<br/>Gemini + Pydantic CaseExtraction]
    C --> P{{RunnableParallel}}
    P --> D[LLM Task 2: Customer Email<br/>CustomerEmail]
    P --> E[LLM Task 3: Case Summary<br/>CaseSummary]
    D --> G[validators.py<br/>grounding check]
    E --> W[writers.py]
    G --> W
    C --> W
    W --> O1[output/structured_data/*.json]
    W --> O2[output/customer_emails/*.txt]
    W --> O3[output/case_summaries/*.md]
    W --> O4[output/final_report.csv]
```

Plain-text version:
```
data/*.txt|pdf|docx
      │  (ThreadPoolExecutor: N documents in parallel)
      ▼
 load_document ──(error)──► FAILED row in CSV
      ▼
 [LLM 1] Extraction ──► CaseExtraction (Pydantic-validated)
      ├──────────────┬───────────────┐   RunnableParallel
      ▼              ▼               │
 [LLM 2] Email   [LLM 3] Summary     │
      ▼              ▼               │
 grounding check     │               │
      └──────► writers ◄─────────────┘
               ├─ structured_data/<file>.json
               ├─ customer_emails/<file>.txt
               ├─ case_summaries/<file>.md
               └─ final_report.csv
```

## Technology Stack
| Purpose | Technology |
|---|---|
| Language | Python 3.10+ |
| LLM | Google Gemini (free tier, `gemini-3.5-flash-lite` by default) |
| LLM framework | LangChain (`langchain-core`, `langchain-google-genai`): prompt templates, `with_structured_output`, `RunnableParallel` |
| Structured outputs | Pydantic v2 |
| File parsing | `pypdf`, `python-docx` |
| Retries | `tenacity` (Gemini `retryDelay`-aware + exponential backoff with jitter) |
| Review UI | `streamlit`, `pandas` (`app.py` — offline review + live batch runner) |
| Config | `python-dotenv` (`.env`) |
| Logging | Python `logging` (console + rotating `logs/run.log`) |
| Tests | `unittest` with fake LLM chains (offline) |
| Sample data | `reportlab` (generates the sample PDFs) |

## Project Structure
```
complaint-processing-system/
├── main.py                    # CLI entry point (batch run + --skip-existing)
├── app.py                     # Streamlit dashboard (offline review + live batch runner)
├── src/
│   ├── config.py              # Settings from .env, validation
│   ├── logger.py              # Console + file logging
│   ├── loaders.py             # File discovery and text extraction (txt/pdf/docx)
│   ├── schemas.py             # Pydantic models (CaseExtraction, CustomerEmail, CaseSummary, CasePriority, ProcessingResult)
│   ├── prompts.py             # Prompt templates for the 3 tasks
│   ├── llm.py                 # Gemini client + retryDelay-aware logged retry wrapper
│   ├── chains.py              # Extraction chain + parallel email/summary chains
│   ├── workflow.py            # Per-document orchestration + batch runner
│   ├── validators.py          # Grounding / anti-hallucination checks (email + summary)
│   └── writers.py             # JSON / email / summary files, reloader & final_report.csv
├── scripts/make_sample_docs.py  # Regenerates the sample input documents
├── tests/                     # Offline tests for the pipeline and dashboard (no API key needed)
├── data/                      # Sample input documents
├── output/                    # Sample output from a real run
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

**Prerequisites:** Python 3.10+, a free Gemini API key from <https://aistudio.google.com/apikey>.

```bash
git clone <repo-url>
cd complaint-processing-system
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
# then edit .env and set GOOGLE_API_KEY
```

### Environment variables
| Variable | Required | Default | Description |
|---|---|---|---|
| `GOOGLE_API_KEY` | **yes** | – | Gemini API key |
| `MODEL_NAME` | no | `gemini-3.5-flash-lite` | Gemini chat model |
| `TEMPERATURE` | no | `0.2` | Low = consistent, factual output |
| `MAX_WORKERS` | no | `1` | Documents processed in parallel |
| `MAX_RETRIES` | no | `5` | Attempts per LLM call (5 gives ~60s of backoff, enough for the per-minute limit to reset) |
| `MAX_INPUT_CHARS` | no | `20000` | Truncation limit per document |
| `COMPANY_NAME` | no | `BrightHome Electronics` | Used in email sign-off |
| `DATA_DIR` / `OUTPUT_DIR` / `LOG_DIR` | no | `data` / `output` / `logs` | Folders |
| `LOG_LEVEL` | no | `INFO` | Logging level |

## How to Run
```bash
python main.py                         # process everything in data/
python main.py --skip-existing         # reuse already-generated outputs in output/
python main.py --workers 3             # override parallelism
python main.py --data path/to/docs --output path/to/out

streamlit run app.py                   # launch review dashboard & interactive batch runner

python -m unittest discover -s tests -t . -v   # offline tests, no API key needed
python scripts/make_sample_docs.py             # regenerate sample inputs
```

## Sample Input
`data/` contains 8 fictional documents that cover different cases:

| File | Format | Scenario | What it tests |
|---|---|---|---|
| `complaint_001.pdf` | PDF | Double charge, refund issued | Resolved case, supporting documents present |
| `complaint_002.pdf` | PDF | Repeated washing-machine failure, burning smell | Escalation, safety risk, high priority |
| `complaint_003.txt` | TXT | Call log: late delivery | **No email address**: email must not invent one |
| `complaint_004.docx` | DOCX | Rude store staff | Customer asks for escalation |
| `complaint_005.pdf` | PDF | Broadband outage, technician booked | In-progress case |
| `enquiry_006.docx` | DOCX | Extended warranty question | **Not a complaint** (`is_complaint = No`) |
| `complaint_007.txt` | TXT | Wrong item delivered (email format) | Contact details in the email header and signature |
| `corrupted_008.pdf` | PDF | Invalid file | **Error handling**: reported as FAILED, batch continues |

## Sample Output
After `python main.py`:
```
output/
├── structured_data/complaint_001_pdf.json    # validated CaseExtraction + grounding warnings
├── customer_emails/complaint_001_pdf.txt     # To / Subject / Body
├── case_summaries/complaint_001_pdf.md       # Overview, key issue, action, status, next action, priority
└── final_report.csv                          # one row per input document (including failures)
```
Output files are named `<stem>_<extension>` so that `x.pdf` and `x.txt` don't overwrite each other. The committed `output/` folder holds a real sample run.

`final_report.csv` columns: `source_file, processing_status, customer_name, email, phone, product_or_service, complaint_category, is_complaint, escalation_required, supporting_document_available, case_status, priority, issue_description, recommended_next_action, grounding_warnings, error, duration_seconds`.

Example console log:
```
INFO | worker_0 | src.workflow | [complaint_002.pdf] extracted: category=Product Defect status=Escalated escalation=True
ERROR| worker_1 | src.workflow | [corrupted_008.pdf] file error: Could not read corrupted_008.pdf: PdfStreamError ...
INFO | MainThread | main | Done in 41.3s: 7 succeeded, 1 failed, 0 flagged for review.
```

## Why I built it this way
- **Three focused prompts instead of one large one:** a single "do everything" prompt was tempting, but smaller prompts are easier to test and debug, and the output is more reliable. The email and summary use the *validated* extraction, so they build on clean, structured facts.
- **Structured output through Pydantic** (`llm.with_structured_output(Model)`): the app never saves raw LLM text. Enums restrict category, status, and priority (`CasePriority`) to known values, and optional fields allow `null` rather than a guess.
- **Parallelism at two levels:** email and summary run together within a document, and documents run concurrently in a thread pool. Worker count is configurable to stay inside free-tier rate limits.
- **Defence in depth against hallucination:** prompt rules ("never invent refunds, dates, ticket numbers…"), low temperature, the source document passed to every generation step, and a **deterministic grounding check** after generation.
- **Prompt-injection hygiene:** document text is wrapped in `<document>` tags, and the model is told to treat it as data, not instructions.
- **Failure isolation:** `CaseWorkflow.process` never raises. Every failure becomes a `FAILED` row with the reason, so one bad file can't stop the batch. Non-retryable errors (invalid API key, unknown model) fail fast without retrying.
- **Configuration over hard-coding:** model, concurrency, retries, folders and company name all come from `.env`.

## Problems I ran into
A few things that didn't go to plan, and what I changed because of them:

- **The default model disappeared.** I started with `gemini-2.5-flash`, but with a newly created API key every call came back as `404 NOT_FOUND`: the model is no longer offered to new users. I switched to `gemini-3.5-flash-lite`, which is now the default.
- **My retry logic made that worse.** The 404 was retried with backoff like any other error, so the run wasted about a minute before failing. "Model not found" / "no longer available" are now treated as permanent errors that fail immediately, and there's a unit test for it.
- **Free-tier rate limits.** The free tier allows 15 requests per minute, and every document needs 3 calls. With 2 workers and 3 retries, two documents failed with `429 RESOURCE_EXHAUSTED` because the backoff (about 12 seconds in total) gave up before the minute was over. One worker and 5 retries (about 60 seconds of backoff) gets the whole sample batch through.
- **Emails came out as one long paragraph.** The content was fine, but greeting, body and sign-off were all on one line. Asking for the layout explicitly in both the prompt and the Pydantic field description fixed it.

## Limitations
- Scanned or image-only PDFs have no text layer and are reported as FAILED (no OCR).
- The grounding check is pattern-based (amounts, emails, phones, IDs). It can't catch every unsupported claim written in prose.
- Category and priority come from the LLM, so borderline cases may vary slightly between runs.
- The Gemini free tier has per-minute request limits (15 requests/minute for `gemini-3.5-flash-lite` at the time of writing). Each document needs 3 requests, so batches are slowed by backoff. Keep `MAX_WORKERS` low and `MAX_RETRIES` at 5 or more; with fewer retries, documents can be marked FAILED before the limit resets.
- Very long documents are truncated to `MAX_INPUT_CHARS` rather than chunked.
- Emails are drafts for a human to review; nothing is sent automatically.
- The exact wording of emails changes between runs, so a detail (for example, that a case was escalated) can appear in one run and be left out in the next.

## What I'd do next
- OCR for scanned PDFs (e.g. Tesseract or Gemini Vision), since real complaint attachments are often photos or scans.
- Chunk long documents instead of truncating them at `MAX_INPUT_CHARS`.
- Track token usage and estimated cost per document in `final_report.csv`.
- Persist processed cases to a local SQLite database for cross-run duplicate detection.
