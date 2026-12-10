"""LangChain chains: one focused chain per AI task (prompt | LLM with structured output)."""

from __future__ import annotations

from dataclasses import dataclass

from langchain_core.runnables import Runnable, RunnableParallel

from .config import Settings
from .llm import build_llm, with_logged_retry
from .prompts import EMAIL_PROMPT, EXTRACTION_PROMPT, SUMMARY_PROMPT
from .schemas import CaseExtraction, CaseSummary, CustomerEmail


@dataclass(frozen=True)
class WorkflowChains:
    """The two runnables the workflow calls for each document: extraction first, then generation."""

    extraction: Runnable    # {file_name, document_text} -> CaseExtraction
    generation: Runnable    # {extraction_json, document_text, company_name}
                            #   -> {"email": CustomerEmail, "summary": CaseSummary}


def build_chains(settings: Settings) -> WorkflowChains:
    """Build the extraction chain and the parallel email + summary chain, each wrapped in the retry policy."""
    llm = build_llm(settings)

    extraction_chain = EXTRACTION_PROMPT | llm.with_structured_output(CaseExtraction)
    email_chain = EMAIL_PROMPT | llm.with_structured_output(CustomerEmail)
    summary_chain = SUMMARY_PROMPT | llm.with_structured_output(CaseSummary)

    # Email and summary both depend only on the extraction, so they run concurrently.
    generation = RunnableParallel(
        email=with_logged_retry(email_chain, "customer_email", settings),
        summary=with_logged_retry(summary_chain, "case_summary", settings),
    )

    return WorkflowChains(
        extraction=with_logged_retry(extraction_chain, "extraction", settings),
        generation=generation,
    )
