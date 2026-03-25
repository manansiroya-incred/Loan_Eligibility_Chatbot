"""
V2 Gemini Verdict Service — LLM-assisted eligibility assessment.

Called once at the end of the conversation (after all questions answered)
when the V2 toggle is active. Sends the full applicant profile + V1 rules
engine result to Gemini and gets a parallel, holistic verdict.

This file has no knowledge of conversation flow, session state, or UI.
It builds a prompt, calls Gemini, parses the response, and returns a dict.

Also provides get_improvement_plan() for rejected/manual_review applicants.
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


# ─────────────────────────────────────────────────────────────────────────────
# Gemini client (reuses same pattern as document_extractor.py)
# ─────────────────────────────────────────────────────────────────────────────

_gemini_model = None


def _get_model():
    """Lazy-init the Gemini GenerativeModel."""
    global _gemini_model
    if _gemini_model is not None:
        return _gemini_model

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY not found in .env")

    import google.generativeai as genai
    genai.configure(api_key=api_key)
    _gemini_model = genai.GenerativeModel("gemini-2.5-flash")
    return _gemini_model


# ─────────────────────────────────────────────────────────────────────────────
# Indian currency formatting
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_inr(amount) -> str:
    """Format a number as Indian rupees: ₹12,50,000"""
    try:
        n = int(float(amount))
    except (ValueError, TypeError):
        return str(amount)
    if n < 0:
        return f"-₹{_fmt_inr(-n)[1:]}"
    s = str(n)
    if len(s) <= 3:
        return f"₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    parts = []
    while rest:
        parts.append(rest[-2:])
        rest = rest[:-2]
    parts.reverse()
    return f"₹{','.join(parts)},{last3}"


# ─────────────────────────────────────────────────────────────────────────────
# Prompt builders
# ─────────────────────────────────────────────────────────────────────────────

def _build_context(loan_type: str, config: dict) -> str:
    """Section 1: Who you are and what you're evaluating."""
    product = "Personal Loan" if loan_type == "personal_loan" else "Education Loan"
    limits = config["product_limits"]
    lines = [
        f"You are a senior credit analyst at InCred Finance, an Indian NBFC.",
        f"You are evaluating a {product} application.",
        f"This is an indicative pre-qualification assessment, not a binding credit decision.",
        f"",
        f"Product parameters:",
        f"  Loan amount range: {_fmt_inr(limits['min_amount'])} to {_fmt_inr(limits['max_amount'])}",
    ]
    if loan_type == "personal_loan":
        lines.append(f"  Tenure range: {limits['min_tenure_months']}–{limits['max_tenure_months']} months")
        lines.append(f"  Assumed interest rate: {limits['assumed_interest_rate_pa']*100:.0f}% p.a.")
    else:
        lines.append(f"  Assumed interest rate: {limits['assumed_interest_rate_pa']*100:.0f}% p.a.")
        lines.append(f"  Collateral required above: {_fmt_inr(limits.get('collateral_required_above', 0))}")
        grace = config.get("moratorium", {}).get("grace_period_months", 12)
        lines.append(f"  Grace period after course: {grace} months")
    lines.append(f"  Verdict thresholds: 0–2 pts = Approved, 3–5 pts = Manual Review, 6+ pts = Rejected")
    return "\n".join(lines)


def _build_pl_summary(data: dict) -> str:
    """Section 2: Applicant summary for Personal Loan."""
    emp = data.get("employment_type", "unknown")
    lines = [
        "APPLICANT PROFILE:",
        "",
        "Demographics:",
        f"  Date of birth: {data.get('dob', 'N/A')}",
        f"  Employment type: {emp}",
        f"  Residence: {data.get('residence_type', 'N/A')}",
        f"  Address duration: {data.get('address_duration', 'N/A')}",
        f"  City: {data.get('city_of_residence', 'N/A')}",
        f"  Dependants: {data.get('dependants', 'N/A')}",
        f"  Indian resident: {data.get('is_indian_resident', 'N/A')}",
        "",
    ]
    if emp == "salaried":
        lines.extend([
            "Income & Employment:",
            f"  Net monthly salary: {_fmt_inr(data.get('net_monthly_salary', 0))}",
            f"  Current employer tenure: {data.get('current_employer_tenure', 'N/A')}",
            f"  Total work experience: {data.get('total_work_experience', 'N/A')}",
            f"  Employer category: {data.get('employer_category', 'N/A')}",
            f"  Salary consistency: {data.get('salary_consistency', 'N/A')}",
        ])
    else:
        lines.extend([
            "Income & Business:",
            f"  Net monthly income: {_fmt_inr(data.get('monthly_net_income_se', 0))}",
            f"  Business vintage: {data.get('business_vintage', 'N/A')}",
            f"  Business category: {data.get('business_category', 'N/A')}",
            f"  Income consistency: {data.get('income_consistency_se', 'N/A')}",
            f"  Business income nature: {data.get('business_income_nature', 'N/A')}",
        ])
    lines.extend([
        f"  ITR filed: {data.get('itr_filed', 'N/A')}",
        "",
        "Credit Profile:",
        f"  CIBIL score: {data.get('cibil_score', 'N/A')}",
        f"  NPA / write-off history: {data.get('has_npa_or_writeoff', 'N/A')}",
        f"  Recent overdue history (2yr): {data.get('recent_overdue_history', 'N/A')}",
        f"  Credit history length: {data.get('credit_history_length', 'N/A')}",
        f"  Owns other property: {data.get('owns_other_property', 'N/A')}",
        "",
        "Existing Obligations:",
        f"  Has active loans: {data.get('has_active_loans', 'N/A')}",
        f"  Active loan count: {data.get('active_loan_count', 0)}",
        f"  Total existing EMI: {_fmt_inr(data.get('total_existing_emi', 0))}",
        f"  EMI composition: {', '.join(data.get('existing_loan_types', [])) or 'N/A'}",
        f"  EMI bounce history: {data.get('emi_bounce_history', 'N/A')}",
        f"  Credit enquiries (6m): {data.get('credit_enquiries_6m', 'N/A')}",
        f"  Has credit cards: {data.get('has_credit_cards', 'N/A')}",
        f"  Credit card utilisation: {data.get('credit_card_utilisation', 'N/A')}",
        "",
        "Loan Request:",
        f"  Amount: {_fmt_inr(data.get('loan_amount', 0))}",
        f"  Tenure: {data.get('tenure_months', 'N/A')} months",
        f"  Purpose: {data.get('loan_purpose', 'N/A')}",
    ])
    return "\n".join(lines)


def _build_el_summary(data: dict) -> str:
    """Section 2: Applicant summary for Education Loan."""
    student = data.get("student", {})
    co = data.get("co_applicant", {})
    lines = [
        "APPLICANT PROFILE:",
        "",
        "Student:",
        f"  Date of birth: {student.get('dob', 'N/A')}",
        f"  Admission confirmed: {student.get('has_admission_offer', 'N/A')}",
        f"  Institution type: {student.get('institution_category', 'N/A')}",
        f"  Course type: {student.get('course_type', 'N/A')}",
        f"  Last exam score: {student.get('last_exam_score_bucket', 'N/A')}",
        f"  Course duration: {student.get('course_duration_months', 'N/A')} months",
        f"  Total course fee: {_fmt_inr(student.get('total_course_fee', 0))}",
        f"  Study destination: {student.get('study_destination', 'N/A')}",
        f"  Post-degree support: {', '.join(student.get('student_employment_context', [])) or 'N/A'}",
        "",
        "Co-Applicant:",
        f"  Relationship: {co.get('relationship', 'N/A')}",
        f"  Date of birth: {co.get('dob', 'N/A')}",
        f"  Employment type: {co.get('employment_type', 'N/A')}",
        f"  Net monthly income: {_fmt_inr(co.get('net_monthly_income', 0))}",
        f"  Employment tenure: {co.get('employment_tenure', 'N/A')}",
        f"  ITR filed: {co.get('itr_filed', 'N/A')}",
        f"  Address duration: {co.get('address_duration', 'N/A')}",
        f"  CIBIL score: {co.get('cibil_score', 'N/A')}",
        f"  NPA / write-off: {co.get('has_npa_or_writeoff', 'N/A')}",
        f"  Has active loans: {co.get('has_active_loans', 'N/A')}",
        f"  Active loan count: {co.get('active_loan_count', 0)}",
        f"  Total existing EMI: {_fmt_inr(co.get('total_existing_emi', 0))}",
        f"  EMI bounce history: {co.get('emi_bounce_history', 'N/A')}",
        f"  Dependants: {co.get('dependants', 'N/A')}",
        f"  Additional financial assets: {', '.join(co.get('coapplicant_additional_assets', [])) or 'N/A'}",
        f"  Collateral offered: {co.get('collateral_offered', 'N/A')}",
        "",
        "Loan Request:",
        f"  Amount: {_fmt_inr(data.get('loan_amount', 0))}",
        f"  Fee funding sources: {', '.join(data.get('fee_funding_sources', [])) or 'N/A'}",
    ]
    return "\n".join(lines)


def _build_derivations(data: dict, loan_type: str) -> str:
    """Section 3: Derived calculations."""
    lines = ["DERIVED CALCULATIONS:"]
    if loan_type == "personal_loan":
        foir = data.get("_foir")
        lines.append(f"  FOIR (existing EMIs / income): {foir:.1%}" if foir is not None else "  FOIR: N/A")
        emi = data.get("_proposed_emi")
        lines.append(f"  Proposed EMI: {_fmt_inr(emi)}" if emi else "  Proposed EMI: N/A")
        tor = data.get("_total_obligations_ratio")
        lines.append(f"  Total obligations ratio (existing + proposed EMI / income): {tor:.1%}" if tor is not None else "  Total obligations ratio: N/A")
        lti = data.get("_loan_to_income_ratio")
        lines.append(f"  Loan-to-income ratio: {lti:.2f}x" if lti is not None else "  Loan-to-income ratio: N/A")
    else:
        co = data.get("co_applicant", {})
        foir = co.get("_foir")
        lines.append(f"  Co-applicant FOIR: {foir:.1%}" if foir is not None else "  Co-applicant FOIR: N/A")
        tor = co.get("_total_obligations_ratio")
        lines.append(f"  Co-applicant total obligations ratio: {tor:.1%}" if tor is not None else "  Co-applicant total obligations: N/A")
        emi = data.get("_proposed_emi_el")
        lines.append(f"  Proposed EMI: {_fmt_inr(emi)}" if emi else "  Proposed EMI: N/A")
        eff = data.get("_effective_tenure_months")
        lines.append(f"  Effective tenure (course + grace): {eff} months" if eff else "  Effective tenure: N/A")
        ltc = data.get("_loan_to_course_fee_ratio")
        lines.append(f"  Loan-to-course-fee ratio: {ltc:.2f}x" if ltc is not None else "  Loan-to-course-fee ratio: N/A")
    return "\n".join(lines)


def _build_rules_summary(rule_results: list, messages: dict, loan_type: str) -> str:
    """Section 4: What V1 decided and why."""
    total_pts = sum(r.get("penalty_points", 0) for r in rule_results)
    failed = [r for r in rule_results if r.get("penalty_points", 0) > 0]
    t1_fail = next((r for r in rule_results if r.get("tier") == 1 and r.get("outcome") == "fail"), None)

    if total_pts <= 2:
        v1_verdict = "Approved"
    elif total_pts <= 5:
        v1_verdict = "Manual Review"
    else:
        v1_verdict = "Rejected"

    if t1_fail:
        v1_verdict = f"Rejected (Tier 1 hard knockout: {t1_fail['rule_id']})"

    lines = [
        "RULES ENGINE (V1) VERDICT:",
        f"  Final verdict: {v1_verdict}",
        f"  Total penalty points: {total_pts}",
        f"  Threshold: 0-2 = Approved, 3-5 = Manual Review, 6+ = Rejected",
    ]
    if t1_fail:
        lines.append(f"  Tier 1 failure: {t1_fail['rule_id']} — immediate rejection, points not applicable")

    if failed:
        lines.append("")
        lines.append("  Rules that failed or were borderline:")
        reasons_map = messages.get(loan_type, {}).get("tier2_3_rejection_reasons", {})
        for r in failed:
            rid = r["rule_id"]
            reason = reasons_map.get(rid, rid)
            lines.append(f"    - {rid}: {reason} (outcome={r['outcome']}, +{r['penalty_points']} pts)")

    t3_triggered = [r for r in rule_results if r.get("tier") == 3 and r.get("outcome") == "fail"]
    if t3_triggered:
        lines.append("")
        lines.append("  Tier 3 conjunctive risks triggered:")
        for r in t3_triggered:
            lines.append(f"    - {r['rule_id']}: {r.get('message', '')}")

    return "\n".join(lines)


_RESPONSE_SCHEMA = """{
    "verdict": "approved" | "manual_review" | "rejected",
    "confidence": "high" | "medium" | "low",
    "reasoning": "Plain language explanation of your decision",
    "key_strengths": ["list of positive factors"],
    "key_concerns": ["list of risk factors"],
    "agreement_with_rules_engine": true | false,
    "disagreement_explanation": "Only populated when you disagree with V1",
    "factors_rules_engine_missed": ["contextual factors V1 could not capture"],
    "factors_rules_engine_overcounted": ["things V1 penalised that you consider acceptable"]
}"""


def _build_instruction() -> str:
    """Section 5: What to do."""
    return f"""INSTRUCTION:
1. First, form YOUR OWN verdict independently based on the applicant profile above.
2. Then compare your verdict with the rules engine verdict.
3. Explain your reasoning in plain language suitable for a loan officer at an Indian NBFC.
4. Use Indian lending context throughout — CIBIL norms, FOIR standards, salary ranges typical in India.
5. Identify what the rules engine got right.
6. Identify what the rules engine may have missed (contextual factors) or overcounted (penalties that are too harsh given the full picture).
7. You MUST return a confidence level. Low confidence is valuable — it signals genuine ambiguity.

Return ONLY valid JSON matching this exact schema. No prose, no markdown, no code fences:
{_RESPONSE_SCHEMA}"""


# ─────────────────────────────────────────────────────────────────────────────
# Main API
# ─────────────────────────────────────────────────────────────────────────────

def get_gemini_verdict(
    applicant_data: dict,
    rule_results: list,
    loan_type: str,
    config: dict,
    messages: dict,
) -> dict:
    """
    Call Gemini for a parallel eligibility verdict.
    Returns a structured dict matching the response schema.
    On any failure, returns {"verdict": None, "error": "..."}.
    """
    try:
        model = _get_model()

        # Build the 5-section prompt
        sections = [
            _build_context(loan_type, config),
            "",
            _build_pl_summary(applicant_data) if loan_type == "personal_loan" else _build_el_summary(applicant_data),
            "",
            _build_derivations(applicant_data, loan_type),
            "",
            _build_rules_summary(rule_results, messages, loan_type),
            "",
            _build_instruction(),
        ]
        prompt = "\n".join(sections)

        response = model.generate_content(
            prompt,
            generation_config={"temperature": 0.0},
        )
        text = response.text.strip()

        # Strip markdown code fences if Gemini wraps the JSON
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3].strip()
        if text.startswith("```json"):
            text = text[7:]
            if text.endswith("```"):
                text = text[:-3].strip()

        result = json.loads(text)

        # Validate required keys
        required = ("verdict", "confidence", "reasoning", "key_strengths",
                     "key_concerns", "agreement_with_rules_engine")
        for key in required:
            if key not in result:
                result[key] = None if key != "agreement_with_rules_engine" else True

        # Normalise verdict value
        v = (result.get("verdict") or "").lower().replace(" ", "_")
        if v not in ("approved", "manual_review", "rejected"):
            v = "manual_review"  # safe default
        result["verdict"] = v

        return result

    except json.JSONDecodeError as e:
        print(f"[gemini_verdict] JSON parse error: {e}")
        return {"verdict": None, "error": f"Gemini returned invalid JSON: {e}"}
    except Exception as e:
        print(f"[gemini_verdict] API call failed: {e}")
        return {"verdict": None, "error": f"Gemini unavailable — {e}"}


# ─────────────────────────────────────────────────────────────────────────────
# Improvement plan (for rejected / manual_review)
# ─────────────────────────────────────────────────────────────────────────────

_IMPROVEMENT_SCHEMA = """{
    "improvements": [
        {
            "area": "Name of the area that needs improvement",
            "current": "The applicant's current value",
            "needed": "What is needed to pass",
            "suggestion": "Specific actionable advice",
            "timeline": "Estimated time to achieve this"
        }
    ],
    "estimated_reapply_timeline": "Overall estimated time before reapplying",
    "summary": "A supportive, encouraging paragraph explaining what changes would help"
}"""


def get_improvement_plan(
    applicant_data: dict,
    failed_rules: list,
    loan_type: str,
    config: dict,
) -> dict:
    """
    Generate a personalised improvement plan for rejected/manual_review applicants.
    Returns structured improvement suggestions. On failure, returns error dict.
    """
    try:
        model = _get_model()

        product = "Personal Loan" if loan_type == "personal_loan" else "Education Loan"
        summary = _build_pl_summary(applicant_data) if loan_type == "personal_loan" else _build_el_summary(applicant_data)
        derivations = _build_derivations(applicant_data, loan_type)

        # Build failed rules description
        failed_desc = []
        for r in failed_rules:
            if r.get("penalty_points", 0) > 0 or r.get("outcome") == "fail":
                failed_desc.append(f"  - {r['rule_id']}: outcome={r['outcome']}, +{r.get('penalty_points', 0)} pts")

        prompt = f"""You are a helpful financial advisor at InCred Finance, an Indian NBFC.
An applicant was assessed for a {product} and did not qualify for immediate approval.

{summary}

{derivations}

Rules that caused issues:
{chr(10).join(failed_desc) if failed_desc else "  (Tier 1 hard rejection — see above)"}

Your task: Generate a personalised, encouraging improvement plan. For each area that needs
improvement, explain what the applicant's current status is, what is needed, and give specific,
actionable advice with a realistic timeline. Be supportive — the goal is to help them become
eligible, not to discourage them.

Use Indian financial context (CIBIL improvement timelines, typical salary growth, EMI reduction
strategies common in India).

Return ONLY valid JSON matching this schema. No prose, no markdown:
{_IMPROVEMENT_SCHEMA}"""

        response = model.generate_content(
            prompt,
            generation_config={"temperature": 0.0},
        )
        text = response.text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3].strip()
        if text.startswith("```json"):
            text = text[7:]
            if text.endswith("```"):
                text = text[:-3].strip()

        return json.loads(text)

    except Exception as e:
        print(f"[gemini_verdict] improvement plan failed: {e}")
        return {"error": f"Could not generate improvement plan: {e}"}
