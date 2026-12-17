# Changelog

## Dashboard, resumable batches and stricter checks

**Added**
- `app.py`: a Streamlit dashboard to filter cases, read the source text, summary and JSON, edit and save email drafts, upload documents and run a batch. Looking at saved results doesn't need an API key.
- `--skip-existing`: reuses results already in `output/`, so a re-run doesn't spend API quota on finished documents. Processing times are kept, and a document that has changed since its last run is processed again.
- Management summaries now get the same check as emails: amounts, email addresses, phone numbers and reference IDs must appear in the source document.
- Email drafts are checked again when they are edited in the dashboard.

**Changed**
- `priority` is now a fixed list (Low, Medium, High, Critical) instead of free text.
- On a 429 error the app waits for the `retryDelay` Gemini sends (plus 1 second, 90 at most). Without one, it falls back to exponential backoff.
- Each file in `output/structured_data/` also stores the processing time and a hash of the source document, which `--skip-existing` relies on.
- New dependencies: `streamlit` and `pandas`.

**Tests**
- 13 tests, up from 6. The new ones cover `--skip-existing`, the priority list, the summary check, `retryDelay` and editing a draft in the dashboard.
- `tests/test_pipeline.py` can now be run directly without missing the retry tests.

**Known limits**
- After saving an edited draft, the warning count and `final_report.csv` only update on the next batch run.
- If a source document changes, its new email replaces any edits saved to the old one.
