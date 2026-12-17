"""Pydantic schemas that define every structured LLM output and the pipeline result."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ComplaintCategory(str, Enum):
    """The categories a case can be filed under. The model must pick one of these."""

    BILLING = "Billing"
    PRODUCT_DEFECT = "Product Defect"
    DELIVERY = "Delivery"
    SERVICE_QUALITY = "Service Quality"
    TECHNICAL = "Technical"
    WARRANTY = "Warranty"
    GENERAL_ENQUIRY = "General Enquiry"
    OTHER = "Other"


class CaseStatus(str, Enum):
    """The status a case can have, based only on what the document says."""

    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    ESCALATED = "Escalated"
    CLOSED = "Closed"


class CasePriority(str, Enum):
    """Urgency level assigned to a case for internal operations triage."""

    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class CaseExtraction(BaseModel):
    """Structured facts extracted from one customer document (LLM task 1)."""

    customer_name: Optional[str] = Field(
        None, description="Full name of the customer exactly as written. null if not stated."
    )
    email: Optional[str] = Field(
        None, description="Customer email address exactly as written. null if not stated."
    )
    phone: Optional[str] = Field(
        None, description="Customer phone number exactly as written. null if not stated."
    )
    product_or_service: Optional[str] = Field(
        None, description="Product or service the document is about. null if not stated."
    )
    complaint_category: ComplaintCategory = Field(
        description="Best-fitting category for the issue."
    )
    issue_description: str = Field(
        description="One to three sentence factual description of the customer's issue."
    )
    resolution_provided: Optional[str] = Field(
        None,
        description="Resolution or action already taken by the company, as stated in the "
                    "document. null if no resolution is mentioned.",
    )
    is_complaint: bool = Field(
        description="True if the customer is complaining about a problem; false for a plain "
                    "enquiry, request or feedback without a grievance."
    )
    escalation_required: bool = Field(
        description="True if the document says the case was or should be escalated, the "
                    "customer requests escalation, or there are safety/legal/repeat-failure "
                    "concerns."
    )
    supporting_document_available: bool = Field(
        description="True only if the document mentions attachments, receipts, invoices, "
                    "photos, recordings or other supporting evidence."
    )
    case_status: CaseStatus = Field(
        description="Current status of the case based only on the document."
    )


class CustomerEmail(BaseModel):
    """Customer-facing response email (LLM task 2)."""

    subject: str = Field(description="Concise email subject line.")
    body: str = Field(
        description="Full email body in plain text: greeting line, short paragraphs separated "
        "by blank lines, then the sign-off on its own lines."
    )


class CaseSummary(BaseModel):
    """Internal management case summary (LLM task 3)."""

    case_overview: str = Field(description="Two to three sentence overview of the case.")
    key_issue: str = Field(description="The core problem in one sentence.")
    action_taken: str = Field(
        description="Actions already taken, or 'No action recorded' if none are stated."
    )
    current_status: str = Field(description="Current status of the case.")
    recommended_next_action: str = Field(
        description="Specific, practical next step for the support team."
    )
    priority: CasePriority = Field(
        description="Urgency level: Critical (safety/legal), High (escalation/repeat), "
                    "Medium (standard open), or Low (resolved/simple enquiry)."
    )


class ProcessingStatus(str, Enum):
    """Whether the app managed to process a document, not the status of the customer's case."""

    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class ProcessingResult(BaseModel):
    """Outcome of running the whole workflow on one document."""

    source_file: str
    output_stem: str
    status: ProcessingStatus
    extraction: Optional[CaseExtraction] = None
    email: Optional[CustomerEmail] = None
    summary: Optional[CaseSummary] = None
    grounding_warnings: list[str] = Field(default_factory=list)
    error: Optional[str] = None
    duration_seconds: float = 0.0
    source_sha256: str = ""
    reused: bool = False
