"""
Document field extraction via Gemini API.

In Version 1, Gemini is used ONLY to read structured fields from uploaded
documents (POI, POA, income proof, etc.). It never makes eligibility
decisions — that is the rules engine's job.

Accepted documents (per spec):
    POI/POA: PAN card, Aadhaar card, Passport, Voter ID, Driving licence,
             Utility bill, Rental agreement
    Income:  Payslip, Bank statement
    EL-only: Admission / offer letter, Fee structure document,
             Marksheet (last qualifying exam)

Approach: A single universal prompt is sent to Gemini along with the uploaded
file. There are NO separate parsers per document type — Gemini identifies the
document and extracts all relevant fields. This handles format variation
naturally across users and institutions.

Flow:
    1. User uploads a document (PDF or image).
    2. app.py calls extract_fields(image_bytes, loan_type, mime_type).
    3. Gemini identifies the document type and returns relevant fields as JSON.
    4. Controller shows confirmation: "I can see your salary is ₹X. Is that correct?"
    5. On confirmation, values are stored in applicant_data.

Requires GEMINI_API_KEY in a .env file.
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


# ─────────────────────────────────────────────────────────────────────────────
# Gemini client setup
# ─────────────────────────────────────────────────────────────────────────────

_gemini_model = None


def _get_model():
    """Lazy-init the Gemini GenerativeModel."""
    global _gemini_model
    if _gemini_model is not None:
        return _gemini_model

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "GEMINI_API_KEY not found. "
            "Create a .env file in the project root with: GEMINI_API_KEY=your_key"
        )

    import google.generativeai as genai
    genai.configure(api_key=api_key)
    _gemini_model = genai.GenerativeModel("gemini-2.5-flash")
    return _gemini_model


# ─────────────────────────────────────────────────────────────────────────────
# Accepted document types (per spec)
# ─────────────────────────────────────────────────────────────────────────────

# Common documents accepted for both loan types
COMMON_DOCUMENTS = [
    "PAN card",
    "Aadhaar card",
    "Passport",
    "Voter ID",
    "Driving licence",
    "Utility bill",
    "Rental agreement",
    "Payslip / Salary slip",
    "Bank statement",
]

# Additional documents for Education Loan
EL_ADDITIONAL_DOCUMENTS = [
    "Admission / Offer letter",
    "Fee structure document",
    "Marksheet (last qualifying exam)",
]


def get_accepted_documents(loan_type: str) -> list[str]:
    """Return the list of accepted document names for the given loan type."""
    docs = list(COMMON_DOCUMENTS)
    if loan_type == "education_loan":
        docs.extend(EL_ADDITIONAL_DOCUMENTS)
    return docs


# ─────────────────────────────────────────────────────────────────────────────
# Universal extraction prompt
# ─────────────────────────────────────────────────────────────────────────────

_PL_EXTRACTION_PROMPT = """You are a document field extractor for a loan application system.

The user has uploaded a document as part of a Personal Loan application. The document could be any of:
PAN card, Aadhaar card, Passport, Voter ID, Driving licence, Utility bill, Rental agreement, Payslip / Salary slip, or Bank statement.

Examine the document and extract ALL fields you can find from the following list. Return ONLY a valid JSON object. For any field you cannot find or read, set its value to null. Do not guess — only extract what is clearly visible.

Fields to extract:
{
  "document_type": string (what type of document this is),
  "full_name": string,
  "date_of_birth": string (ISO format YYYY-MM-DD if visible),
  "pan_number": string,
  "aadhaar_number": string (last 4 digits only if visible),
  "address": string,
  "net_monthly_salary": number (take-home / net pay from payslip),
  "employer_name": string (from payslip),
  "total_emi_debits": number (recurring EMI debits from bank statement),
  "average_monthly_balance": number (from bank statement)
}

Return ONLY the JSON object. No explanation, no markdown formatting."""

_EL_EXTRACTION_PROMPT = """You are a document field extractor for a loan application system.

The user has uploaded a document as part of an Education Loan application. The document could be any of:
PAN card, Aadhaar card, Passport, Voter ID, Driving licence, Utility bill, Rental agreement, Payslip / Salary slip, Bank statement, Admission / Offer letter, Fee structure document, or Marksheet.

Examine the document and extract ALL fields you can find from the following list. Return ONLY a valid JSON object. For any field you cannot find or read, set its value to null. Do not guess — only extract what is clearly visible.

Fields to extract:
{
  "document_type": string (what type of document this is),
  "full_name": string,
  "date_of_birth": string (ISO format YYYY-MM-DD if visible),
  "pan_number": string,
  "aadhaar_number": string (last 4 digits only if visible),
  "address": string,
  "net_monthly_salary": number (take-home / net pay from payslip — this is the co-applicant's income),
  "employer_name": string (from payslip),
  "total_emi_debits": number (recurring EMI debits from bank statement),
  "institution_name": string (from admission letter),
  "course_name": string (from admission letter),
  "course_duration_months": number (course duration in months, from admission letter),
  "total_course_fee": number (total fee from admission letter or fee structure),
  "last_exam_percentage": number (percentage from marksheet)
}

Return ONLY the JSON object. No explanation, no markdown formatting."""


# ─────────────────────────────────────────────────────────────────────────────
# Field mapping: Gemini output key → (data_key, data_namespace)
# ─────────────────────────────────────────────────────────────────────────────

# Personal Loan: all fields go into flat applicant_data
PL_FIELD_MAPPING: dict[str, tuple[str, str | None]] = {
    "full_name": ("full_name", None),
    "date_of_birth": ("dob", None),
    "address": ("address", None),
    "net_monthly_salary": ("net_monthly_salary", None),
    "employer_name": ("employer_name", None),
    "total_emi_debits": ("total_existing_emi", None),
}

# Education Loan: student fields → "student" namespace, co-applicant → "co_applicant"
EL_FIELD_MAPPING: dict[str, tuple[str, str | None]] = {
    # Co-applicant fields (income/identity docs are co-applicant's)
    "full_name": ("full_name", "co_applicant"),
    "date_of_birth": ("dob", "co_applicant"),
    "net_monthly_salary": ("net_monthly_income", "co_applicant"),
    "total_emi_debits": ("total_existing_emi", "co_applicant"),
    # Student fields (from admission letter, marksheet, fee structure)
    "institution_name": ("institution_name", "student"),
    "course_name": ("course_name", "student"),
    "course_duration_months": ("course_duration_months", "student"),
    "total_course_fee": ("total_course_fee", "student"),
    "last_exam_percentage": ("last_exam_percentage", "student"),
}


def _get_field_mapping(loan_type: str) -> dict[str, tuple[str, str | None]]:
    return PL_FIELD_MAPPING if loan_type == "personal_loan" else EL_FIELD_MAPPING


# ─────────────────────────────────────────────────────────────────────────────
# Core extraction function
# ─────────────────────────────────────────────────────────────────────────────

def extract_fields(
    image_bytes: bytes,
    loan_type: str,
    mime_type: str = "image/png",
) -> dict:
    """
    Send a document to Gemini and return extracted fields as a dict.

    Uses a single universal prompt — Gemini identifies the document type
    and extracts all relevant fields. No separate parsers per doc type.

    Args:
        image_bytes: raw bytes of the uploaded file
        loan_type: "personal_loan" or "education_loan"
        mime_type: MIME type of the file

    Returns:
        dict of extracted field values, or {"error": "..."} on failure.
    """
    prompt = _PL_EXTRACTION_PROMPT if loan_type == "personal_loan" else _EL_EXTRACTION_PROMPT

    try:
        model = _get_model()
        response = model.generate_content(
            [
                {"mime_type": mime_type, "data": image_bytes},
                prompt,
            ],
            generation_config={"temperature": 0.0},
        )
        text = response.text.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3].strip()
        return json.loads(text)
    except json.JSONDecodeError:
        return {"error": "Could not read the document. Please try a clearer image."}
    except Exception as e:
        return {"error": str(e)}


def is_available() -> bool:
    """Check whether the Gemini API key is configured."""
    return bool(os.getenv("GEMINI_API_KEY"))


# ─────────────────────────────────────────────────────────────────────────────
# Prefill helpers
# ─────────────────────────────────────────────────────────────────────────────

def build_confirmation_items(
    extracted: dict,
    loan_type: str,
    applicant_data: dict | None = None,
) -> list[dict]:
    """
    Given Gemini's extracted dict, return a list of confirmation items for the UI.

    Only includes fields that:
        - Are not None in the extraction
        - Have a mapping for this loan type
        - Are not already answered in applicant_data (if provided)

    Returns:
        [{"field_label": "Net monthly salary", "value": 45000,
          "data_key": "net_monthly_salary", "data_namespace": None}, ...]
    """
    mapping = _get_field_mapping(loan_type)
    items = []
    for gemini_key, (data_key, ns) in mapping.items():
        val = extracted.get(gemini_key)
        if val is None:
            continue

        # Skip if already answered
        if applicant_data is not None:
            target = applicant_data.get(ns, {}) if ns else applicant_data
            if data_key in target:
                continue

        items.append({
            "field_label": _humanise(data_key),
            "value": val,
            "data_key": data_key,
            "data_namespace": ns,
        })
    return items


def _humanise(key: str) -> str:
    """Turn a data_key like 'net_monthly_salary' into 'Net monthly salary'."""
    return key.replace("_", " ").capitalize()
