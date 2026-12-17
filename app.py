"""Streamlit dashboard for reviewing processed complaint cases and running batch jobs.

Run:
    streamlit run app.py

Works out of the box on existing files in output/ (no API key needed to review results).
When GOOGLE_API_KEY is configured in .env, you can also upload new documents and run
the live LLM pipeline directly from the sidebar.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import PROJECT_ROOT, ConfigError, load_settings
from src.loaders import (
    SUPPORTED_EXTENSIONS,
    DocumentLoadError,
    list_documents,
    load_document,
    output_stem_for,
)
from src.logger import setup_logging
from src.schemas import ProcessingStatus
from src.validators import check_grounding
from src.workflow import CaseWorkflow, run_batch
from src.writers import OutputWriter

st.set_page_config(
    page_title="AI Complaint & Case Processing System",
    page_icon="📋",
    layout="wide",
)


def _read_text(path: Path) -> str:
    """Return UTF-8 text from path, or an empty string if the file does not exist."""
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _load_report(output_dir: Path) -> pd.DataFrame:
    """Load final_report.csv into a DataFrame (returns empty DataFrame if missing)."""
    report_path = output_dir / "final_report.csv"
    if not report_path.exists():
        return pd.DataFrame()
    return pd.read_csv(report_path, encoding="utf-8-sig").fillna("")


def _run_pipeline_from_ui(data_dir: Path, output_dir: Path, workers: int, skip_existing: bool) -> None:
    """Run the batch from the sidebar and show any configuration error there."""
    try:
        settings = load_settings(str(data_dir), str(output_dir), workers)
    except ConfigError as exc:
        st.sidebar.error(f"Configuration error: {exc}")
        return

    setup_logging(settings.log_dir, settings.log_level)
    try:
        paths = list_documents(settings.data_dir)
    except FileNotFoundError as exc:
        st.sidebar.error(str(exc))
        return

    if not paths:
        st.sidebar.warning("No supported documents (.txt, .pdf, .docx) found.")
        return

    from src.chains import build_chains  # imported lazily so offline review needs no LLM deps

    writer = OutputWriter(settings.output_dir)
    workflow = CaseWorkflow(build_chains(settings), settings)
    existing_loader = writer.load_existing_result if skip_existing else None

    with st.spinner(f"Processing {len(paths)} document(s) with {settings.model_name}..."):
        results = run_batch(
            workflow,
            paths,
            settings.max_workers,
            on_result=writer.save_result,
            existing_loader=existing_loader,
        )
        writer.write_report(results)

    # Drop the old draft of any reprocessed case, or the editor would keep showing (and could save) it.
    for r in results:
        if not r.reused:
            st.session_state.pop(f"email_{r.output_stem}", None)

    ok = sum(r.status == ProcessingStatus.SUCCESS for r in results)
    failed = len(results) - ok
    # Shown by render_sidebar after the rerun, which would otherwise wipe it.
    st.session_state["batch_message"] = f"Batch complete: {ok} succeeded, {failed} failed."
    st.rerun()


def render_sidebar() -> tuple[Path, Path]:
    """Render folder settings, document uploader, and batch-run controls in the sidebar."""
    st.sidebar.title("Workflow Controls")

    data_str = st.sidebar.text_input("Input folder (data/)", value=str(PROJECT_ROOT / "data"))
    output_str = st.sidebar.text_input("Output folder (output/)", value=str(PROJECT_ROOT / "output"))
    data_dir = Path(data_str)
    output_dir = Path(output_str)

    st.sidebar.divider()
    st.sidebar.subheader("Upload New Documents")
    uploaded_files = st.sidebar.file_uploader(
        "Add .txt, .pdf, or .docx files to input folder",
        type=[ext.lstrip(".") for ext in sorted(SUPPORTED_EXTENSIONS)],
        accept_multiple_files=True,
    )
    if uploaded_files and st.sidebar.button("Save Uploaded Files", use_container_width=True):
        data_dir.mkdir(parents=True, exist_ok=True)
        saved = 0
        for uf in uploaded_files:
            safe_name = Path(uf.name).name
            (data_dir / safe_name).write_bytes(uf.getbuffer())
            saved += 1
        st.sidebar.success(f"Saved {saved} file(s) to {data_dir.name}/")

    st.sidebar.divider()
    st.sidebar.subheader("Run Live Batch Pipeline")
    workers = st.sidebar.slider("Parallel workers (MAX_WORKERS)", min_value=1, max_value=4, value=1)
    skip_existing = st.sidebar.checkbox(
        "Skip already-processed files (--skip-existing)",
        value=True,
        help="Reuses saved outputs in output/ instead of re-calling the Gemini API.",
    )
    if st.sidebar.button("Run Batch Processing", type="primary", use_container_width=True):
        _run_pipeline_from_ui(data_dir, output_dir, workers, skip_existing)
    if message := st.session_state.pop("batch_message", None):
        st.sidebar.success(message)

    st.sidebar.caption(
        "Reviewing existing outputs works offline without an API key. "
        "Set GOOGLE_API_KEY in .env to run new documents."
    )
    return data_dir, output_dir


def render_kpis(df: pd.DataFrame) -> None:
    """Show the totals for the batch."""
    total = len(df)
    succeeded = int((df["processing_status"] == "SUCCESS").sum())
    failed = total - succeeded
    escalations = int((df["escalation_required"] == "Yes").sum())
    flagged = int((df["grounding_warnings"].astype(str).str.strip() != "").sum())

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Documents", total)
    c2.metric("Succeeded", succeeded)
    c3.metric("Failed (Isolated)", failed)
    c4.metric("Escalations", escalations)
    c5.metric("Grounding Warnings", flagged)


def render_case_inspector(row: pd.Series, data_dir: Path, output_dir: Path) -> None:
    """Show source document, structured JSON, editable email draft, and management summary."""
    source_file = str(row["source_file"])
    status = str(row["processing_status"])

    st.subheader(f"Case Inspector: {source_file}")
    if status != "SUCCESS":
        st.error(f"Processing failed: {row.get('error', 'Unknown error')}")
        return

    banner = st.empty()  # filled once the current draft has been checked
    source_text, source_error = "", ""
    try:
        source_text = load_document(data_dir / source_file, max_chars=20000).text
    except DocumentLoadError as exc:
        source_error = str(exc)

    stem = output_stem_for(Path(source_file))
    json_path = output_dir / "structured_data" / f"{stem}.json"
    email_path = output_dir / "customer_emails" / f"{stem}.txt"
    summary_path = output_dir / "case_summaries" / f"{stem}.md"

    tab_email, tab_summary, tab_json, tab_source = st.tabs(
        ["Customer Email Draft", "Management Summary", "Structured JSON", "Original Source Text"]
    )

    with tab_email:
        email_text = _read_text(email_path)
        edited_email = st.text_area(
            "Review or edit the draft before sending:",
            value=email_text,
            height=300,
            key=f"email_{stem}",
        )
        # Re-check the draft as it is now; keep the saved warnings about the other outputs.
        warnings = [w for w in str(row["grounding_warnings"]).split("; ") if w and " in email: " not in w]
        warnings += check_grounding(edited_email, source_text)
        if not source_text:
            banner.warning(f"This draft can't be checked against its source document. {source_error}")
        elif warnings:
            banner.warning(f"Please review, not found in the source document: {'; '.join(warnings)}")
        else:
            banner.success("Grounding check passed: 0 unverified amounts, contacts, or reference IDs.")

        col_save, col_dl = st.columns([1, 1])
        if col_save.button("Save Edits to Disk", key=f"save_{stem}"):
            email_path.write_text(edited_email, encoding="utf-8")
            if source_text and json_path.exists():  # so the next --skip-existing report agrees
                payload = json.loads(_read_text(json_path))
                payload["grounding_warnings"] = warnings
                json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            st.toast(f"Saved updated draft to {email_path.name}")
        col_dl.download_button(
            "Download Email (.txt)",
            data=edited_email,
            file_name=email_path.name,
            mime="text/plain",
            key=f"dl_{stem}",
        )

    with tab_summary:
        md_text = _read_text(summary_path)
        if md_text:
            st.markdown(md_text)
        else:
            st.info("No case summary file found.")

    with tab_json:
        raw_json = _read_text(json_path)
        if raw_json:
            st.json(json.loads(raw_json))
        else:
            st.info("No structured JSON file found.")

    with tab_source:
        if source_text:
            st.code(source_text, language="text")
        else:
            st.error(source_error)


def main() -> None:
    """Draw the whole page."""
    data_dir, output_dir = render_sidebar()

    st.title("AI Customer Complaint & Case Processing System")
    st.caption(
        "Review processed complaints, edit the email drafts and run new batches."
    )

    df = _load_report(output_dir)
    if df.empty:
        st.info(
            f"No consolidated report found at `{output_dir / 'final_report.csv'}`. "
            "Run `python main.py` or click **Run Batch Processing** in the sidebar."
        )
        return

    render_kpis(df)
    st.divider()

    # Interactive filters
    f1, f2, f3 = st.columns(3)
    statuses = ["All"] + sorted(s for s in df["processing_status"].unique() if s)
    priorities = ["All"] + [p for p in ("Critical", "High", "Medium", "Low") if p in set(df["priority"])]
    categories = ["All"] + sorted(c for c in df["complaint_category"].unique() if c)

    sel_status = f1.selectbox("Processing Status", statuses)
    sel_priority = f2.selectbox("Priority", priorities)
    sel_category = f3.selectbox("Category", categories)

    filtered = df.copy()
    if sel_status != "All":
        filtered = filtered[filtered["processing_status"] == sel_status]
    if sel_priority != "All":
        filtered = filtered[filtered["priority"] == sel_priority]
    if sel_category != "All":
        filtered = filtered[filtered["complaint_category"] == sel_category]

    st.subheader(f"Consolidated Case Report ({len(filtered)} of {len(df)} documents)")
    display_cols = [
        "source_file",
        "processing_status",
        "customer_name",
        "complaint_category",
        "is_complaint",
        "escalation_required",
        "case_status",
        "priority",
        "grounding_warnings",
        "duration_seconds",
    ]
    st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True)

    st.download_button(
        "Download Filtered Report (CSV)",
        data=filtered.to_csv(index=False).encode("utf-8-sig"),
        file_name="final_report_filtered.csv",
        mime="text/csv",
    )

    st.divider()
    if not filtered.empty:
        selected_file = st.selectbox(
            "Select a document to inspect & review:",
            options=filtered["source_file"].tolist(),
        )
        selected_row = filtered[filtered["source_file"] == selected_file].iloc[0]
        render_case_inspector(selected_row, data_dir, output_dir)


if __name__ == "__main__":
    main()
