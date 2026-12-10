"""Generate the sample complaint documents in data/ (txt, pdf, docx + one corrupt file).

All people, companies, emails and phone numbers are fictional.
Run:  python scripts/make_sample_docs.py
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

SAMPLES: dict[str, str] = {
    "complaint_001.pdf": """CUSTOMER COMPLAINT FORM - BrightHome Electronics
Case Reference: CMP-10231
Date Received: 03 November 2026
Customer Name: Priya Raman
Email: priya.raman@example.com
Phone: +91 98450 11223
Product: BrightHome Smart TV 55" (Order ORD-778812)

Complaint Details:
I was charged twice for my Smart TV order. My bank statement shows two debits of Rs 42,999 on
01 November 2026. I only placed one order. I have attached a screenshot of my bank statement
and the order invoice.

Resolution Provided:
Billing team verified the duplicate transaction and initiated a refund of Rs 42,999 on
04 November 2026. Customer informed that the refund will reflect in 5-7 working days.

Escalation: Not required.
Status: Resolved - awaiting customer confirmation of refund receipt.""",

    "complaint_002.pdf": """CUSTOMER COMPLAINT - PRODUCT DEFECT
Case Reference: CMP-10245
Customer: Arjun Mehta | arjun.mehta@example.com | +91 99000 45678
Product: BrightHome FrontLoad Washing Machine 8kg, purchased 12 August 2026

Issue:
The washing machine stopped spinning and showed error code E21 for the third time in two months.
A technician visited on 02 October and 20 October 2026 and replaced the drain pump both times,
but the problem returned. During the last cycle the machine also produced a burning smell.
Customer has shared photos of the error display and both technician job sheets.

Customer Request: Full replacement of the unit. Customer states he will approach the consumer
forum if the issue is not resolved.

Agent Notes: Repeat failure plus a possible electrical safety issue. Case escalated to the
Service Quality Manager on 06 November 2026. No resolution yet.""",

    "complaint_003.txt": """Call log transcript summary - Inbound support line
Date: 05 November 2026
Caller: Mr. Ravi Kulkarni
Callback number: +91 91234 56780

Mr. Kulkarni called about his order of a BrightHome microwave oven (order ORD-781104). The order
was promised for delivery on 28 October 2026 but has not arrived. The tracking page has shown
"In transit" for 9 days. He said he has called twice before and nobody called him back.
He did not provide an email address.

Agent action: Raised an internal query with the logistics partner. No delivery date
confirmed yet. Customer is frustrated and expects an update within 48 hours.""",

    "complaint_004.docx": """Customer Feedback - Store Visit Complaint
Case Reference: CMP-10260
Name: Sneha Iyer
Email: sneha.iyer@example.com

I visited the BrightHome store at Koramangala, Bengaluru on 02 November 2026 to ask about
an exchange offer. The staff member at the counter was rude, ignored my questions and told me
to "check the website". I waited 40 minutes and left without help. I recorded part of the
conversation on my phone and can share it.

I want this complaint escalated to the store manager and an apology.

Internal note: Complaint logged. Store manager not yet informed.""",

    "complaint_005.pdf": """SUPPORT TICKET - BrightHome Connect Broadband
Ticket: CMP-10271
Subscriber: Fatima Sheikh
Email: fatima.sheikh@example.com
Phone: +91 97411 33445
Service: BrightHome Connect 100 Mbps fibre plan

Problem Reported (04 November 2026): Internet connection drops every evening between 7 PM and
11 PM. Customer works from home and is losing working hours. Speed tests during these hours
show below 5 Mbps.

Action Taken: Remote line diagnostics found high signal loss on the fibre line. A field
technician visit has been scheduled for 08 November 2026 between 10 AM and 1 PM.

Status: In progress.""",

    "enquiry_006.docx": """Customer Enquiry
From: Karan Singh (karan.singh@example.com)
Phone: +91 98860 77889
Date: 06 November 2026

Hello, I bought a BrightHome refrigerator (model BH-FR320) in June 2026. I would like to know
whether I can purchase an extended warranty for an additional two years, and what the
process is. Everything with the fridge is working fine, I just want extra coverage.

Thanks,
Karan""",

    "complaint_007.txt": """From: Meera Nair <meera.nair@example.com>
To: support@brighthome.example
Subject: Wrong item delivered - need urgent help
Date: Fri, 6 Nov 2026 09:14

Hi team,

I ordered a BrightHome 1.5 ton split AC (order ORD-779950) but received a 1 ton window AC instead.
The delivery person left before I could open the box. I have photos of the box label and the
invoice that clearly shows the 1.5 ton split model.

Please arrange pickup and send the correct unit. Summer guests arrive soon so this is urgent.

Regards,
Meera Nair
+91 90080 12121""",
}


def write_txt(path: Path, text: str) -> None:
    """Save the sample text as a plain .txt file."""
    path.write_text(text + "\n", encoding="utf-8")


def write_docx(path: Path, text: str) -> None:
    """Save the sample as a Word file, using the first line as the heading."""
    doc = Document()
    lines = text.splitlines()
    doc.add_heading(lines[0], level=1)
    for line in lines[1:]:
        doc.add_paragraph(line)
    doc.save(str(path))


def write_pdf(path: Path, text: str) -> None:
    """Save the sample as a PDF, using the first line as the title and blank lines as spacing."""
    styles = getSampleStyleSheet()
    lines = text.splitlines()
    story = [Paragraph(lines[0], styles["Title"]), Spacer(1, 12)]
    for line in lines[1:]:
        story.append(Paragraph(line, styles["Normal"]) if line.strip() else Spacer(1, 8))
    SimpleDocTemplate(str(path), pagesize=A4).build(story)


WRITERS = {".txt": write_txt, ".docx": write_docx, ".pdf": write_pdf}


def main() -> None:
    """Recreate all sample documents in data/, plus one deliberately corrupt PDF for testing errors."""
    DATA_DIR.mkdir(exist_ok=True)
    for name, text in SAMPLES.items():
        path = DATA_DIR / name
        WRITERS[path.suffix](path, text)
        print(f"created {path.name}")

    # Deliberately broken file to demonstrate graceful error handling.
    (DATA_DIR / "corrupted_008.pdf").write_bytes(b"%PDF-1.4\nthis is not a valid pdf body\n")
    print("created corrupted_008.pdf (intentionally invalid)")


if __name__ == "__main__":
    main()
