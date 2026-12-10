# AI Customer Complaint & Case Processing System

GenAI Development Program (IIT Patna), Final Evaluation, **Project 1: AI-Powered Document Processing & Business Workflow**

A batch LLM workflow that reads customer complaint documents (`.txt`, `.pdf`, `.docx`) from a local folder. For each document it:
1. **extracts structured case data** that is checked against a Pydantic schema,
2. **writes a professional customer response email**,
3. **writes an internal management case summary**.

It then combines the results into a single CSV report.

---

## 1. Problem Statement
Support teams get complaints in many formats: emailed forms, call-log transcripts, PDFs and Word documents. Reading each one, recording the details, writing a reply and briefing management takes a lot of manual work and isn't done the same way every time. The goal is to automate this with an LLM while keeping the output **structured, grounded in the source document and auditable**.

## 2. Solution Overview
- **Ingestion:** every supported file in `data/` is found and its text extracted. Unsupported, corrupt or empty files are logged and skipped without stopping the run.
- **Three separate LLM tasks** run for each document (not one big prompt):

  | # | Task | Input | Output (Pydantic model) |
  |---|------|-------|-------------------------|
  | 1 | Structured extraction | document text | `CaseExtraction` |
  | 2 | Customer email | extraction + document | `CustomerEmail` |
  | 3 | Management summary | extraction + document | `CaseSummary` |

- **Orchestration:** task 1 runs first. Tasks 2 and 3 depend only on its output, so they run **in parallel** (LangChain `RunnableParallel`). Several documents are also processed at the same time (`ThreadPoolExecutor`, controlled by `MAX_WORKERS`).
- **Grounding guardrail:** after generation, a deterministic check flags any amount, email address, phone number or reference ID in the email that does **not** appear in the source document. Flags go to the log and the CSV.
- **Reliability:** every LLM call retries with exponential backoff (for rate limits, timeouts and malformed output), and each retry is logged. A document that still fails is marked `FAILED` in the report; the batch continues.

## 3. Architecture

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

## 4. Technology Stack
| Purpose | Technology |
|---|---|
| Language | Python 3.10+ |
| LLM | Google Gemini (free tier, `gemini-3.5-flash-lite` by default) |
| LLM framework | LangChain (`langchain-core`, `langchain-google-genai`): prompt templates, `with_structured_output`, `RunnableParallel` |
| Structured outputs | Pydantic v2 |
| File parsing | `pypdf`, `python-docx` |
| Retries | `tenacity` (exponential backoff with jitter) |
| Config | `python-dotenv` (`.env`) |
| Logging | Python `logging` (console + rotating `logs/run.log`) |
| Tests | `unittest` with fake LLM chains (offline) |
| Sample data | `reportlab` (generates the sample PDFs) |

## 5. Project Structure
```
complaint-processing-system/
├── main.py                    # CLI entry point (batch run)
├── src/
│   ├── config.py              # Settings from .env, validation
│   ├── logger.py              # Console + file logging
│   ├── loaders.py             # File discovery and text extraction (txt/pdf/docx)
│   ├── schemas.py             # Pydantic models (CaseExtraction, CustomerEmail, CaseSummary, ProcessingResult)
│   ├── prompts.py             # Prompt templates for the 3 tasks
│   ├── llm.py                 # Gemini client + logged retry wrapper
│   ├── chains.py              # Extraction chain + parallel email/summary chains
│   ├── workflow.py            # Per-document orchestration + batch runner
│   ├── validators.py          # Grounding / anti-hallucination checks
│   └── writers.py             # JSON / email / summary files + final_report.csv
├── scripts/make_sample_docs.py  # Regenerates the sample input documents
├── tests/test_pipeline.py     # Offline tests (no API key needed)
├── data/                      # Sample input documents
├── output/                    # Sample output from a real run
├── requirements.txt
├── .env.example
└── README.md
```

## 6. Setup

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

## 7. How to Run
```bash
python main.py                         # process everything in data/
python main.py --workers 3             # override parallelism
python main.py --data path/to/docs --output path/to/out

python -m unittest discover -s tests -t . -v   # offline tests, no API key needed
python scripts/make_sample_docs.py             # regenerate sample inputs
```

## 8. Sample Input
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

## 9. Sample Output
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

## 10. Key Design Decisions
- **Three focused prompts instead of one large one:** each prompt is simpler, easier to test and gives more reliable output. The email and summary use the *validated* extraction, so they build on clean, structured facts.
- **Structured output through Pydantic** (`llm.with_structured_output(Model)`): the app never saves raw LLM text. Enums restrict category and status to known values, and optional fields allow `null` rather than a guess.
- **Parallelism at two levels:** email and summary run together within a document, and documents run concurrently in a thread pool. Worker count is configurable to stay inside free-tier rate limits.
- **Defence in depth against hallucination:** prompt rules ("never invent refunds, dates, ticket numbers…"), low temperature, the source document passed to every generation step, and a **deterministic grounding check** after generation.
- **Prompt-injection hygiene:** document text is wrapped in `<document>` tags, and the model is told to treat it as data, not instructions.
- **Failure isolation:** `CaseWorkflow.process` never raises. Every failure becomes a `FAILED` row with the reason, so one bad file can't stop the batch. Non-retryable errors (invalid API key, unknown model) fail fast without retrying.
- **Configuration over hard-coding:** model, concurrency, retries, folders and company name all come from `.env`.

## 11. Limitations
- Scanned or image-only PDFs have no text layer and are reported as FAILED (no OCR).
- The grounding check is pattern-based (amounts, emails, phones, IDs). It can't catch every unsupported claim written in prose.
- Category and priority come from the LLM, so borderline cases may vary slightly between runs.
- The Gemini free tier has per-minute request limits (15 requests/minute for `gemini-3.5-flash-lite` at the time of writing). Each document needs 3 requests, so batches are slowed by backoff. Keep `MAX_WORKERS` low and `MAX_RETRIES` at 5 or more; with fewer retries, documents can be marked FAILED before the limit resets.
- Very long documents are truncated to `MAX_INPUT_CHARS` rather than chunked.
- Emails are drafts for a human to review; nothing is sent automatically.
