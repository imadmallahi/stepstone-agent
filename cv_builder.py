from __future__ import annotations

from pathlib import Path

from utils import load_cv_text


class CVProfile:
    def __init__(self, cv_text: str | None = None):
        self.cv_text = cv_text or load_cv_text()

    def build_cover_letter(self, job_title: str, company: str | None = None) -> str:
        company = company or "your team"
        return f"""Dear Hiring Team,

I am applying for the position of {job_title} at {company}. I am a Software/System Test Engineer with 6+ years of experience in the automotive and embedded domain, with strong expertise in HIL testing, vehicle validation, diagnostics, CAN communication, and system-level verification.

My experience includes designing and executing test cases, reviewing system requirements, automating regression tests, validating embedded ECUs, and supporting defect analysis and traceability in automotive projects. I have worked with tools such as CANoe, CAPL, Jira, CodeBeamer, GitLab, and diagnostic tools including UDS and VFlash/Trace32. I am also familiar with automotive standards and validation processes including ASPICE, system testing, and structured test reporting.

I particularly enjoy contributing to complex automotive systems where quality, safety, and traceability are critical. I would be pleased to contribute to your team and support the delivery of reliable software solutions.

Thank you for your time and consideration. I would welcome the opportunity to discuss my profile in more detail.

Kind regards,
Ahmed Filali
"""

    def summary_keywords(self):
        return [
            "Software/System Test Engineer",
            "Automotive",
            "HIL testing",
            "CANoe",
            "CAPL",
            "UDS",
            "System validation",
            "Embedded testing",
            "ASPICE",
            "Regression testing",
        ]
