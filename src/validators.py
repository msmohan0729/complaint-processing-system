"""Deterministic post-generation checks (a cheap hallucination guardrail).

The LLM is instructed not to invent facts, but we also verify it: any money amount,
email address, phone number or ticket/order-like ID in the generated email or
management summary must also appear in the source document. Anything else is flagged
for human review.
"""

from __future__ import annotations

import re

from .schemas import CaseExtraction, CaseSummary

_PATTERNS = {
    "amount": re.compile(r"(?:₹|Rs\.?|INR|\$|USD|€)\s?\d[\d,]*(?:\.\d+)?", re.IGNORECASE),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "phone": re.compile(r"\+?\d[\d\s-]{8,}\d"),
    "reference": re.compile(r"\b[A-Z]{2,}[-#]?\d{3,}\b"),
}


def _normalise(text: str) -> str:
    # Ignore spacing, commas and hyphens so "+91 98765-43210" matches "+919876543210".
    return re.sub(r"[\s,\-]", "", text).lower()


def check_grounding(generated_text: str, source_text: str, target: str = "email") -> list[str]:
    """Return human-readable warnings for facts in generated_text missing from source_text."""
    source_norm = _normalise(source_text)
    warnings: list[str] = []
    for kind, pattern in _PATTERNS.items():
        for match in set(pattern.findall(generated_text)):
            if _normalise(match) not in source_norm:
                warnings.append(f"Unverified {kind} in {target}: {match.strip()}")
    return sorted(warnings)


def check_summary_grounding(summary: CaseSummary, source_text: str) -> list[str]:
    """Verify factual fields in the management summary against the source document."""
    factual_text = "\n".join([summary.case_overview, summary.key_issue, summary.action_taken])
    return check_grounding(factual_text, source_text, target="summary")


def check_extraction(extraction: CaseExtraction, source_text: str) -> list[str]:
    """Flag extracted contact details that do not literally occur in the source."""
    source_norm = _normalise(source_text)
    warnings = []
    for field in ("email", "phone"):
        value = getattr(extraction, field)
        if value and _normalise(value) not in source_norm:
            warnings.append(f"Extracted {field} not found verbatim in source: {value}")
    return warnings
