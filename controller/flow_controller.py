"""
Flow controller — orchestrates the conversation between UI and rules engine.

Responsibilities:
    1. Tracks which batch we are on and which question within that batch.
    2. After each batch completes, triggers derived calculations and rule evaluations.
    3. Returns FlowEvent dicts to app.py — the controller never touches Streamlit directly.
    4. Handles special cases: EL-T1-03 mid-batch, PL-T3-05 hard reject, PL-T3-07 tenure suggestion,
       EL batch 4 skip (collateral not required for small loans).

FlowEvent types (returned to app.py):
    "ask_question"          – present the next question
    "batch_complete"        – all questions in the current batch are answered
    "tier1_rejection"       – immediate end, show rejection message
    "hard_rejection"        – PL-T3-05 triggered mid-evaluation
    "tenure_suggestion"     – PL-T3-07 fired, show Yes / No buttons
    "verdict"               – final eligibility result
    "skip_batch"            – controller decided to skip this batch entirely
    "conversation_ended"    – nothing more to do
"""

import json
from pathlib import Path

from controller.question_bank import (
    get_active_questions_for_batch,
    get_batch_label,
    BATCH_COUNT,
)
from engine.rules_engine import (
    evaluate_rules,
    get_tier1_failure,
    get_hard_reject,
    get_suggestion,
    compute_final_verdict,
)
from services.session_logger import (
    log_answer as _db_log_answer,
    log_derived_calculation as _db_log_calc,
    log_rule_evaluation as _db_log_rule,
    log_batch_summary as _db_log_batch,
    complete_session as _db_complete,
    generate_session_report as _db_report,
    update_last_batch_outcome as _db_update_batch_outcome,
)
from engine.calculators import (
    compute_foir,
    compute_proposed_emi,
    compute_loan_to_income_ratio,
    compute_total_obligations_ratio,
    compute_coapplicant_foir,
    compute_effective_tenure_el,
    compute_proposed_emi_el,
    compute_loan_to_course_fee_ratio,
    compute_el_total_obligations_ratio,
)


# ─────────────────────────────────────────────────────────────────────────────
# Config loading
# ─────────────────────────────────────────────────────────────────────────────

_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


def _load_json(filename: str) -> dict:
    with open(_CONFIG_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


PL_CONFIG = _load_json("personal_loan_rules.json")
EL_CONFIG = _load_json("education_loan_rules.json")
MESSAGES = _load_json("messages.json")


def get_config(loan_type: str) -> dict:
    return PL_CONFIG if loan_type == "personal_loan" else EL_CONFIG


# ─────────────────────────────────────────────────────────────────────────────
# Rules scheduled per batch
# ─────────────────────────────────────────────────────────────────────────────

PL_BATCH_RULES: dict[int, list[str]] = {
    0: ["PL-T1-09", "PL-T1-10"],
    1: ["PL-T1-01", "PL-T1-02", "PL-T1-08", "PL-T2-16"],
    2: [
        "PL-T1-03", "PL-T1-04",
        "PL-T2-04", "PL-T2-05", "PL-T2-06", "PL-T2-07", "PL-T2-14",
        "PL-T3-05",
    ],
    3: ["PL-T2-11", "PL-T2-17"],
    4: [
        "PL-T1-05", "PL-T1-06", "PL-T1-07", "PL-T1-ITR",
        "PL-T2-03", "PL-T2-18", "PL-T3-03", "PL-T3-04",
    ],
    5: [
        "PL-T2-01", "PL-T2-02", "PL-T2-08", "PL-T2-09",
        "PL-T2-10", "PL-T2-12", "PL-T2-13",
        "PL-T3-01", "PL-T3-02", "PL-T3-06",
        "PL-T3-07",
        "PL-T2-15",
    ],
}

EL_BATCH_RULES: dict[int, list[str]] = {
    0: ["EL-T1-06", "EL-T1-07"],
    1: ["EL-T1-01", "EL-T1-02", "EL-T1-03"],
    2: ["EL-T2-05", "EL-T2-06", "EL-T2-07", "EL-T2-09", "EL-T2-11", "EL-T2-16"],
    3: ["EL-T1-04", "EL-T1-05", "EL-T2-04", "EL-T2-10", "EL-T2-15", "EL-T3-05", "EL-T3-07"],
    4: ["EL-T2-08"],  # Only collateral-required rule; T3 rules moved to batch 5
    5: [
        "EL-T1-08", "EL-T1-09", "EL-T1-10",
        "EL-T2-01", "EL-T2-02", "EL-T2-03", "EL-T2-12", "EL-T2-13",
        "EL-T2-14",
        "EL-T3-01", "EL-T3-02", "EL-T3-03", "EL-T3-04", "EL-T3-06",
    ],
}


def _get_batch_rules(loan_type: str) -> dict[int, list[str]]:
    return PL_BATCH_RULES if loan_type == "personal_loan" else EL_BATCH_RULES


# Human-readable rule descriptions for reports
RULE_DESCRIPTIONS: dict[str, str] = {
    "PL-T1-01": "Age must be between 21 and 58",
    "PL-T1-02": "Must have valid employment type",
    "PL-T1-03": "Salaried income >= ₹20,000/month",
    "PL-T1-04": "Self-employed income >= ₹25,000/month",
    "PL-T1-05": "CIBIL score >= 650",
    "PL-T1-06": "No active NPA on credit record",
    "PL-T1-07": "No loan write-off or settlement",
    "PL-T1-08": "Must be Indian resident",
    "PL-T1-09": "Loan amount >= ₹50,000",
    "PL-T1-10": "Loan amount <= ₹40,00,000",
    "PL-T1-11": "City must be in serviceable locations",
    "PL-T1-ITR": "ITR filed for last 2 financial years",
    "PL-T2-01": "FOIR (existing EMIs / income) <= 55%",
    "PL-T2-02": "Total obligations (existing + proposed EMI) <= 55% of income",
    "PL-T2-03": "CIBIL score >= 700 for clean approval",
    "PL-T2-04": "Employment tenure >= 6 months at current employer",
    "PL-T2-05": "Total work experience >= 2 years",
    "PL-T2-06": "Business vintage >= 2 years (self-employed)",
    "PL-T2-07": "Salary / income consistency over past 6 months",
    "PL-T2-08": "No EMI bounce in last 6 months",
    "PL-T2-09": "Loan-to-income ratio <= 10x annual income",
    "PL-T2-10": "Tenure within 12–60 months",
    "PL-T2-11": "Active loans <= 3",
    "PL-T2-12": "Credit enquiries <= 3 in last 6 months",
    "PL-T2-13": "Credit card utilisation <= 75%",
    "PL-T2-14": "Employer / business category risk",
    "PL-T2-15": "Name consistency across uploaded documents",
    "PL-T2-16": "Residency stability (time at current address)",
    "PL-T2-17": "Existing loan composition risk (secured vs unsecured)",
    "PL-T2-18": "Recent overdue payment history (last 2 years)",
    "PL-T3-01": "Rented + dependants >= 2 + income < ₹35,000",
    "PL-T3-02": "Self-employed + vintage < 3 years + loan > ₹10,00,000",
    "PL-T3-03": "Loan > ₹15,00,000 + CIBIL < 720",
    "PL-T3-04": "Credit history < 12 months (thin file)",
    "PL-T3-05": "Employment tenure < 3 months (hard reject)",
    "PL-T3-06": "FOIR > 45% + rented + no owned property",
    "PL-T3-07": "Age > 52 + tenure > 36 months (tenure suggestion)",
    "EL-T1-01": "Student age between 16 and 35",
    "EL-T1-02": "Confirmed admission offer required",
    "EL-T1-03": "Institution must be UGC/AICTE recognised",
    "EL-T1-04": "Co-applicant relationship valid",
    "EL-T1-05": "Co-applicant income >= ₹20,000/month",
    "EL-T1-06": "Loan amount >= ₹50,000",
    "EL-T1-07": "Loan amount <= ₹50,00,000",
    "EL-T1-08": "Co-applicant CIBIL >= 650",
    "EL-T1-09": "No active NPA on co-applicant",
    "EL-T1-10": "No write-off/settlement on co-applicant",
    "EL-T1-11": "Co-applicant city must be in serviceable locations",
    "EL-T2-01": "Co-applicant FOIR <= 50%",
    "EL-T2-02": "Post-moratorium total obligations <= 55%",
    "EL-T2-03": "Co-applicant CIBIL >= 700 for clean approval",
    "EL-T2-04": "Co-applicant employment tenure >= 2 years",
    "EL-T2-05": "Institution tier (premier/top = pass)",
    "EL-T2-06": "Course employability (professional vs general)",
    "EL-T2-07": "Student academic score >= 60%",
    "EL-T2-08": "Collateral required if loan > ₹1.5 crore",
    "EL-T2-09": "Loan amount <= total course fee",
    "EL-T2-10": "Co-applicant ITR filed",
    "EL-T2-11": "Course duration 1–7 years",
    "EL-T2-12": "Co-applicant active loans <= 3",
    "EL-T2-13": "Co-applicant EMI bounce history",
    "EL-T2-14": "Co-applicant name consistency across documents",
    "EL-T2-15": "Co-applicant residency stability",
    "EL-T2-16": "Post-degree repayment support (placement/scholarship)",
    "EL-T3-01": "Large loan + no collateral + lower-tier institution",
    "EL-T3-02": "Co-applicant income < ₹35,000 + loan > ₹10,00,000",
    "EL-T3-03": "Abroad + loan > ₹20,00,000 + no collateral",
    "EL-T3-04": "Low academic score + non-premier institution",
    "EL-T3-05": "Co-applicant near retirement + long course",
    "EL-T3-06": "Co-applicant FOIR > 40% + no collateral",
    "EL-T3-07": "Multiple dependants + low income + high FOIR",
}


# ─────────────────────────────────────────────────────────────────────────────
# FlowEvent constructors
# ─────────────────────────────────────────────────────────────────────────────

def _evt(event_type: str, **kwargs) -> dict:
    return {"type": event_type, **kwargs}


# ─────────────────────────────────────────────────────────────────────────────
# Derived calculations
# ─────────────────────────────────────────────────────────────────────────────

def run_derived_calculations(loan_type: str, batch: int, data: dict, config: dict):
    """
    Compute and store derived values into the applicant_data dict.
    Called after all questions in a batch are answered.
    Derived keys start with underscore (e.g. _foir) to distinguish from raw inputs.
    """
    if loan_type == "personal_loan":
        _derive_pl(batch, data, config)
    else:
        _derive_el(batch, data, config)


def _derive_pl(batch: int, data: dict, config: dict):
    """PL derived calculation triggers."""
    if batch == 3:
        income = _pl_income(data)
        existing_emi = data.get("total_existing_emi", 0)
        if data.get("has_active_loans") is False:
            data["total_existing_emi"] = 0
            existing_emi = 0
        if income > 0:
            data["_foir"] = compute_foir(existing_emi, income)
            _safe_log_calc(data, batch, "foir",
                           {"existing_emis": existing_emi, "income": income}, data["_foir"])

        loan_amount = data.get("loan_amount", 0)
        if income > 0:
            data["_loan_to_income_ratio"] = compute_loan_to_income_ratio(loan_amount, income)
            _safe_log_calc(data, batch, "loan_to_income_ratio",
                           {"loan_amount": loan_amount, "annual_income": income * 12},
                           data["_loan_to_income_ratio"])

    if batch == 5:
        loan_amount = data.get("loan_amount", 0)
        tenure = data.get("tenure_months", 0)
        rate = config["product_limits"]["assumed_interest_rate_pa"]
        proposed_emi = compute_proposed_emi(loan_amount, tenure, rate)
        data["_proposed_emi"] = proposed_emi
        _safe_log_calc(data, batch, "proposed_emi",
                       {"loan_amount": loan_amount, "tenure_months": tenure, "rate_pa": rate},
                       proposed_emi)

        income = _pl_income(data)
        existing_emi = data.get("total_existing_emi", 0)
        if income > 0:
            data["_total_obligations_ratio"] = compute_total_obligations_ratio(
                existing_emi, proposed_emi, income)
            _safe_log_calc(data, batch, "total_obligations_ratio",
                           {"existing_emis": existing_emi, "proposed_emi": proposed_emi, "income": income},
                           data["_total_obligations_ratio"])


def _derive_el(batch: int, data: dict, config: dict):
    """EL derived calculation triggers."""
    co = data.setdefault("co_applicant", {})
    student = data.setdefault("student", {})

    if batch == 2:
        loan_amount = data.get("loan_amount", 0)
        total_fee = student.get("total_course_fee", 0)
        if total_fee > 0:
            data["_loan_to_course_fee_ratio"] = compute_loan_to_course_fee_ratio(loan_amount, total_fee)
            _safe_log_calc(data, batch, "loan_to_course_fee_ratio",
                           {"loan_amount": loan_amount, "total_course_fee": total_fee},
                           data["_loan_to_course_fee_ratio"])

    if batch == 3:
        co_income = co.get("net_monthly_income", 0)
        co_emi = co.get("total_existing_emi", 0)
        if co.get("has_active_loans") is False:
            co["total_existing_emi"] = 0
            co_emi = 0
        if co_income > 0:
            co["_foir"] = compute_coapplicant_foir(co_emi, co_income)
            _safe_log_calc(data, batch, "coapplicant_foir",
                           {"co_existing_emis": co_emi, "co_income": co_income}, co["_foir"])

        grace = config.get("moratorium", {}).get("grace_period_months", 12)
        data["_grace_period_months"] = grace

    if batch == 5:
        course_months = student.get("course_duration_months", 0)
        grace = data.get("_grace_period_months", 12)
        effective = compute_effective_tenure_el(course_months, grace)
        data["_effective_tenure_months"] = effective
        _safe_log_calc(data, batch, "effective_tenure",
                       {"course_months": course_months, "grace_months": grace}, effective)

        loan_amount = data.get("loan_amount", 0)
        rate = config["product_limits"]["assumed_interest_rate_pa"]
        proposed_emi = compute_proposed_emi_el(loan_amount, effective, rate)
        data["_proposed_emi_el"] = proposed_emi
        _safe_log_calc(data, batch, "proposed_emi_el",
                       {"loan_amount": loan_amount, "tenure_months": effective, "rate_pa": rate},
                       proposed_emi)

        co_income = co.get("net_monthly_income", 0)
        co_emi = co.get("total_existing_emi", 0)
        if co_income > 0:
            co["_total_obligations_ratio"] = compute_el_total_obligations_ratio(
                co_emi, proposed_emi, co_income)
            _safe_log_calc(data, batch, "co_total_obligations_ratio",
                           {"co_emis": co_emi, "proposed_emi": proposed_emi, "co_income": co_income},
                           co["_total_obligations_ratio"])


def _pl_income(data: dict) -> float:
    """Return the applicant's monthly income regardless of employment type."""
    if data.get("employment_type") == "salaried":
        return data.get("net_monthly_salary", 0)
    return data.get("monthly_net_income_se", 0)


# ─────────────────────────────────────────────────────────────────────────────
# Logging helpers (safe — never crash the chatbot)
# ─────────────────────────────────────────────────────────────────────────────

def _sid(data: dict) -> str | None:
    """Extract session_id from applicant_data."""
    return data.get("_session_id")


def _build_rule_inputs(rule_id: str, data: dict) -> dict:
    """Extract the specific applicant data values that a rule checks."""
    d = data
    co = data.get("co_applicant", {})
    st_ = data.get("student", {})
    # Map rule IDs to the keys they read
    _MAP = {
        "PL-T1-01": lambda: {"dob": d.get("dob")},
        "PL-T1-02": lambda: {"employment_type": d.get("employment_type")},
        "PL-T1-03": lambda: {"net_monthly_salary": d.get("net_monthly_salary"), "threshold": 20000},
        "PL-T1-04": lambda: {"monthly_net_income_se": d.get("monthly_net_income_se"), "threshold": 25000},
        "PL-T1-05": lambda: {"cibil_score": d.get("cibil_score"), "min": 650},
        "PL-T1-06": lambda: {"has_npa_or_writeoff": d.get("has_npa_or_writeoff")},
        "PL-T1-07": lambda: {"has_npa_or_writeoff": d.get("has_npa_or_writeoff")},
        "PL-T1-08": lambda: {"is_indian_resident": d.get("is_indian_resident")},
        "PL-T1-09": lambda: {"loan_amount": d.get("loan_amount"), "min": 50000},
        "PL-T1-10": lambda: {"loan_amount": d.get("loan_amount"), "max": 4000000},
        "PL-T1-ITR": lambda: {"itr_filed": d.get("itr_filed")},
        "PL-T2-01": lambda: {"_foir": d.get("_foir"), "max": 0.55},
        "PL-T2-02": lambda: {"_total_obligations_ratio": d.get("_total_obligations_ratio"), "max": 0.55},
        "PL-T2-03": lambda: {"cibil_score": d.get("cibil_score"), "clean_min": 700},
        "PL-T2-04": lambda: {"current_employer_tenure": d.get("current_employer_tenure")},
        "PL-T2-05": lambda: {"total_work_experience": d.get("total_work_experience")},
        "PL-T2-06": lambda: {"business_vintage": d.get("business_vintage")},
        "PL-T2-07": lambda: {"salary_consistency": d.get("salary_consistency") or d.get("income_consistency_se")},
        "PL-T2-08": lambda: {"emi_bounce_history": d.get("emi_bounce_history")},
        "PL-T2-09": lambda: {"_loan_to_income_ratio": d.get("_loan_to_income_ratio"), "max": 10},
        "PL-T2-10": lambda: {"tenure_months": d.get("tenure_months")},
        "PL-T2-11": lambda: {"has_active_loans": d.get("has_active_loans"), "active_loan_count": d.get("active_loan_count")},
        "PL-T2-12": lambda: {"credit_enquiries_6m": d.get("credit_enquiries_6m")},
        "PL-T2-13": lambda: {"has_credit_cards": d.get("has_credit_cards"), "credit_card_utilisation": d.get("credit_card_utilisation")},
        "PL-T2-14": lambda: {"employer_category": d.get("employer_category") or d.get("business_category")},
        "PL-T2-15": lambda: {"_doc_names": d.get("_doc_names", [])},
        "PL-T2-16": lambda: {"address_duration": d.get("address_duration")},
        "PL-T2-17": lambda: {"existing_loan_types": d.get("existing_loan_types", [])},
        "PL-T2-18": lambda: {"recent_overdue_history": d.get("recent_overdue_history")},
        "PL-T3-01": lambda: {"residence_type": d.get("residence_type"), "dependants": d.get("dependants"), "income": _pl_income(d)},
        "PL-T3-02": lambda: {"employment_type": d.get("employment_type"), "business_vintage": d.get("business_vintage"), "loan_amount": d.get("loan_amount")},
        "PL-T3-03": lambda: {"loan_amount": d.get("loan_amount"), "cibil_score": d.get("cibil_score")},
        "PL-T3-04": lambda: {"credit_history_length": d.get("credit_history_length")},
        "PL-T3-05": lambda: {"current_employer_tenure": d.get("current_employer_tenure")},
        "PL-T3-06": lambda: {"_foir": d.get("_foir"), "residence_type": d.get("residence_type"), "owns_other_property": d.get("owns_other_property")},
        "PL-T3-07": lambda: {"dob": d.get("dob"), "tenure_months": d.get("tenure_months")},
        "EL-T1-01": lambda: {"student_dob": st_.get("dob")},
        "EL-T1-02": lambda: {"has_admission_offer": st_.get("has_admission_offer")},
        "EL-T1-03": lambda: {"institution_category": st_.get("institution_category")},
        "EL-T1-04": lambda: {"co_relationship": co.get("relationship")},
        "EL-T1-05": lambda: {"co_income": co.get("net_monthly_income"), "min": 20000},
        "EL-T1-06": lambda: {"loan_amount": d.get("loan_amount"), "min": 50000},
        "EL-T1-07": lambda: {"loan_amount": d.get("loan_amount"), "max": 5000000},
        "EL-T1-08": lambda: {"co_cibil": co.get("cibil_score"), "min": 650},
        "EL-T1-09": lambda: {"co_has_npa": co.get("has_npa_or_writeoff")},
        "EL-T1-10": lambda: {"co_has_npa": co.get("has_npa_or_writeoff")},
        "EL-T2-01": lambda: {"co_foir": co.get("_foir"), "max": 0.50},
        "EL-T2-02": lambda: {"co_total_obligations": co.get("_total_obligations_ratio")},
        "EL-T2-03": lambda: {"co_cibil": co.get("cibil_score"), "clean_min": 700},
        "EL-T2-04": lambda: {"co_tenure": co.get("employment_tenure")},
        "EL-T2-05": lambda: {"institution_category": st_.get("institution_category")},
        "EL-T2-06": lambda: {"course_type": st_.get("course_type")},
        "EL-T2-07": lambda: {"last_exam_score": st_.get("last_exam_score_bucket")},
        "EL-T2-08": lambda: {"loan_amount": d.get("loan_amount"), "collateral_offered": co.get("collateral_offered")},
        "EL-T2-09": lambda: {"_loan_to_course_fee_ratio": d.get("_loan_to_course_fee_ratio")},
        "EL-T2-10": lambda: {"co_itr_filed": co.get("itr_filed")},
        "EL-T2-11": lambda: {"course_duration_months": st_.get("course_duration_months")},
        "EL-T2-12": lambda: {"co_active_loans": co.get("has_active_loans"), "co_loan_count": co.get("active_loan_count")},
        "EL-T2-13": lambda: {"co_emi_bounce": co.get("emi_bounce_history")},
        "EL-T2-14": lambda: {"co_doc_names": co.get("_doc_names", [])},
        "EL-T2-15": lambda: {"co_address_duration": co.get("address_duration")},
        "EL-T2-16": lambda: {"student_employment_context": st_.get("student_employment_context", []), "institution_category": st_.get("institution_category"), "course_type": st_.get("course_type")},
        "EL-T3-01": lambda: {"loan_amount": d.get("loan_amount"), "collateral": co.get("collateral_offered"), "institution": st_.get("institution_category")},
        "EL-T3-02": lambda: {"co_income": co.get("net_monthly_income"), "loan_amount": d.get("loan_amount")},
        "EL-T3-03": lambda: {"destination": st_.get("study_destination"), "loan_amount": d.get("loan_amount"), "collateral": co.get("collateral_offered")},
        "EL-T3-04": lambda: {"score": st_.get("last_exam_score_bucket"), "institution": st_.get("institution_category")},
        "EL-T3-05": lambda: {"co_dob": co.get("dob"), "course_months": st_.get("course_duration_months")},
        "EL-T3-06": lambda: {"co_foir": co.get("_foir"), "collateral": co.get("collateral_offered")},
        "EL-T3-07": lambda: {"co_dependants": co.get("dependants"), "co_income": co.get("net_monthly_income"), "co_foir": co.get("_foir")},
    }
    fn = _MAP.get(rule_id)
    if fn:
        try:
            return {k: v for k, v in fn().items() if v is not None}
        except Exception:
            return {}
    return {}


def _safe_log_calc(data: dict, batch: int, name: str, inputs: dict, result):
    try:
        sid = _sid(data)
        if sid:
            _db_log_calc(sid, batch, name, inputs, result)
    except Exception:
        pass


def _safe_log_answer(data: dict, question: dict, batch: int, value, display: str,
                     prefilled: int = 0, confirmed: int | None = None):
    try:
        sid = _sid(data)
        if sid:
            _db_log_answer(sid, question["id"], question["text"], batch,
                           str(value), display, prefilled, confirmed)
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# Answer storage
# ─────────────────────────────────────────────────────────────────────────────

def store_answer(question: dict, value, applicant_data: dict):
    """
    Write a single answer into applicant_data, respecting data_namespace.
    """
    ns = question.get("data_namespace")
    key = question["data_key"]
    if ns is None:
        applicant_data[key] = value
    else:
        applicant_data.setdefault(ns, {})[key] = value


# ─────────────────────────────────────────────────────────────────────────────
# Mid-batch checks
# ─────────────────────────────────────────────────────────────────────────────

def check_mid_batch(
    loan_type: str, question_id: str, applicant_data: dict,
    batch: int = 0, all_rule_results: list | None = None,
) -> dict | None:
    """
    After certain questions are answered, check rules that can fire mid-batch.
    Returns a FlowEvent if the conversation should be interrupted, else None.

    Handles:
        EL-Q04 (institution_category)  → fires EL-T1-03 on "unrecognised"
        PL-Q19 (itr_filed)            → fires PL-T1-ITR on False
        PL-Q20 (has_npa_or_writeoff)  → fires PL-T1-06 / PL-T1-07 on True
        EL-Q22 (co-applicant NPA)     → fires EL-T1-09 / EL-T1-10 on True
    """
    if all_rule_results is None:
        all_rule_results = []
    config = get_config(loan_type)
    msgs = MESSAGES
    lt_key = "personal_loan" if loan_type == "personal_loan" else "education_loan"
    msg_pool = msgs.get(lt_key, {}).get("tier1_rejections", {})

    # EL: Unrecognised institution → immediate fail
    # Evaluate all batch 1 T1 rules that have data, not just EL-T1-03
    if question_id == "EL-Q04":
        batch1_rules = ["EL-T1-01", "EL-T1-02", "EL-T1-03"]
        results = evaluate_rules(applicant_data, config, batch1_rules)
        failure = get_tier1_failure(results)
        if failure:
            all_rule_results.extend(results)
            # Log each rule evaluation
            running = sum(r["penalty_points"] for r in all_rule_results)
            for r in results:
                try:
                    sid = _sid(applicant_data)
                    if sid:
                        desc = RULE_DESCRIPTIONS.get(r["rule_id"], r["rule_id"])
                        inputs = _build_rule_inputs(r["rule_id"], applicant_data)
                        _db_log_rule(
                            sid, batch, r["rule_id"], r["tier"], desc, inputs,
                            r["outcome"], r["penalty_points"], running,
                            r.get("message") if r["outcome"] in ("hard_reject", "fail") else None,
                        )
                except Exception:
                    pass
            # Log batch summary
            batch_points = sum(r["penalty_points"] for r in results)
            _log_batch(applicant_data, batch, loan_type, batch1_rules,
                       failure["rule_id"], batch_points, "rejected")
            return _evt(
                "tier1_rejection",
                rule_id=failure["rule_id"],
                message=msg_pool.get(failure["rule_id"], "You do not meet the eligibility criteria."),
                rule_result=failure,
            )

    # PL: ITR not filed → immediate fail
    if question_id == "PL-Q19":
        results = evaluate_rules(applicant_data, config, ["PL-T1-ITR"])
        failure = get_tier1_failure(results)
        if failure:
            return _evt(
                "tier1_rejection",
                rule_id=failure["rule_id"],
                message=msg_pool.get(failure["rule_id"], "You do not meet the eligibility criteria."),
                rule_result=failure,
            )

    # PL: NPA / write-off → immediate fail
    if question_id == "PL-Q20":
        results = evaluate_rules(applicant_data, config, ["PL-T1-06", "PL-T1-07"])
        failure = get_tier1_failure(results)
        if failure:
            return _evt(
                "tier1_rejection",
                rule_id=failure["rule_id"],
                message=msg_pool.get(failure["rule_id"], "You do not meet the eligibility criteria."),
                rule_result=failure,
            )

    # EL: Co-applicant NPA / write-off → immediate fail
    if question_id == "EL-Q22":
        results = evaluate_rules(applicant_data, config, ["EL-T1-09", "EL-T1-10"])
        failure = get_tier1_failure(results)
        if failure:
            return _evt(
                "tier1_rejection",
                rule_id=failure["rule_id"],
                message=msg_pool.get(failure["rule_id"], "You do not meet the eligibility criteria."),
                rule_result=failure,
            )

    return None


# ─────────────────────────────────────────────────────────────────────────────
# Batch completion — rule evaluation
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_after_batch(
    loan_type: str,
    batch: int,
    applicant_data: dict,
    all_rule_results: list,
) -> dict:
    """
    Called after all questions in a batch are answered and derived calcs run.
    Evaluates scheduled rules, checks for Tier-1 knockout / hard reject / suggestion.

    Returns a FlowEvent:
        - "tier1_rejection"  if a T1 rule failed
        - "hard_rejection"   if PL-T3-05 triggered
        - "tenure_suggestion" if PL-T3-07 fired
        - "batch_complete"   otherwise (proceed to next batch)
    """
    config = get_config(loan_type)
    batch_rules = _get_batch_rules(loan_type)
    rule_ids = batch_rules.get(batch, [])

    if not rule_ids:
        _log_batch(applicant_data, batch, loan_type, [], None, 0, "continued")
        return _evt("batch_complete", batch=batch)

    # Split rules by tier: evaluate T1 first, then T2/T3 only if T1 passes
    t1_ids = [r for r in rule_ids if "-T1-" in r]
    remaining_ids = [r for r in rule_ids if "-T1-" not in r]

    results = []

    # Evaluate Tier 1 rules first
    if t1_ids:
        t1_results = evaluate_rules(applicant_data, config, t1_ids)
        results.extend(t1_results)

    # Check for Tier 1 failure before evaluating remaining rules
    t1_fail = get_tier1_failure(results)

    if t1_fail and remaining_ids:
        # Skip all remaining T2/T3 rules — T1 failure makes them irrelevant
        for rid in remaining_ids:
            results.append({
                "rule_id": rid, "tier": 0, "outcome": "skipped",
                "penalty_points": 0, "message": "Skipped — Tier 1 failure",
            })
    elif remaining_ids:
        # T1 passed — evaluate remaining rules normally
        remaining_results = evaluate_rules(applicant_data, config, remaining_ids)
        results.extend(remaining_results)

    all_rule_results.extend(results)

    # Log each rule evaluation with description and inputs
    cumulative = sum(r["penalty_points"] for r in all_rule_results)
    running = cumulative - sum(r["penalty_points"] for r in results)
    for r in results:
        running += r["penalty_points"]
        try:
            sid = _sid(applicant_data)
            if sid:
                rule_id = r["rule_id"]
                desc = RULE_DESCRIPTIONS.get(rule_id, rule_id)
                inputs = _build_rule_inputs(rule_id, applicant_data)
                _db_log_rule(
                    sid, batch, rule_id, r["tier"], desc, inputs,
                    r["outcome"], r["penalty_points"], running,
                    r.get("message") if r["outcome"] in ("hard_reject", "fail", "suggestion") else None,
                )
        except Exception:
            pass

    batch_points = sum(r["penalty_points"] for r in results)

    # --- Tier 1 knockout ---
    if t1_fail:
        rule_id = t1_fail["rule_id"]
        lt_key = "personal_loan" if loan_type == "personal_loan" else "education_loan"
        msg_pool = MESSAGES.get(lt_key, {}).get("tier1_rejections", {})
        _log_batch(applicant_data, batch, loan_type, rule_ids, rule_id, batch_points, "rejected")
        return _evt(
            "tier1_rejection",
            rule_id=rule_id,
            message=msg_pool.get(rule_id, "You do not meet the eligibility criteria."),
            rule_result=t1_fail,
        )

    # --- Hard reject (PL-T3-05) ---
    hard = get_hard_reject(results)
    if hard:
        rule_id = hard["rule_id"]
        lt_key = "personal_loan" if loan_type == "personal_loan" else "education_loan"
        msg_pool = MESSAGES.get(lt_key, {}).get("tier1_rejections", {})
        _log_batch(applicant_data, batch, loan_type, rule_ids, rule_id, batch_points, "rejected")
        return _evt(
            "hard_rejection",
            rule_id=rule_id,
            message=msg_pool.get(rule_id, hard.get("message", "")),
            rule_result=hard,
        )

    # --- Tenure suggestion (PL-T3-07) ---
    suggestion = get_suggestion(results)
    if suggestion:
        _log_batch(applicant_data, batch, loan_type, rule_ids, None, batch_points, "continued")
        return _evt(
            "tenure_suggestion",
            rule_id=suggestion["rule_id"],
            message=suggestion.get("message", ""),
            suggested_tenure=config.get("tier3_rules", {}).get("age_tenure_max_months", 36),
            current_tenure=applicant_data.get("tenure_months"),
            rule_result=suggestion,
        )

    _log_batch(applicant_data, batch, loan_type, rule_ids, None, batch_points, "continued")
    return _evt("batch_complete", batch=batch)


# ─────────────────────────────────────────────────────────────────────────────
# Final verdict
# ─────────────────────────────────────────────────────────────────────────────

def _log_batch(data: dict, batch: int, loan_type: str, rule_ids: list,
               t1_failure: str | None, pts: int, outcome: str):
    """Log a batch summary row — safe wrapper."""
    try:
        sid = _sid(data)
        if sid:
            label = get_batch_label(loan_type, batch) or f"Batch {batch}"
            cumulative = sum(
                r["penalty_points"] for r in data.get("_all_rule_results_ref", [])
            ) if "_all_rule_results_ref" in data else pts
            _db_log_batch(sid, batch, label, rule_ids, t1_failure, pts, cumulative, outcome)
    except Exception:
        pass


def compute_verdict(loan_type: str, all_rule_results: list, applicant_data: dict | None = None) -> dict:
    """
    After the last batch (batch 5), aggregate all rule results into a final verdict.
    Returns a FlowEvent of type "verdict".
    """
    config = get_config(loan_type)
    verdict_obj = compute_final_verdict(all_rule_results, config, MESSAGES, loan_type)

    # V2: Gemini verdict (only when V2 toggle is active)
    if applicant_data and applicant_data.get("_version") == "v2":
        try:
            from services.gemini_verdict import get_gemini_verdict
            gemini_result = get_gemini_verdict(
                applicant_data, all_rule_results, loan_type, config, MESSAGES
            )
            verdict_obj["gemini_verdict"] = gemini_result
        except Exception as e:
            print(f"[flow_controller] V2 Gemini verdict failed: {e}")
            verdict_obj["gemini_verdict"] = {"verdict": None, "error": str(e)}

    # Log verdict + generate report
    gemini_json = None
    gemini_error = None
    gv = verdict_obj.get("gemini_verdict")
    if gv:
        if gv.get("verdict"):
            gemini_json = json.dumps(gv)
        else:
            gemini_error = gv.get("error", "Unknown error")

    if applicant_data:
        try:
            sid = _sid(applicant_data)
            if sid:
                v = verdict_obj
                _db_complete(sid, v["verdict"], v["total_penalty_points"],
                             v.get("tier1_failure"),
                             gemini_verdict_json=gemini_json,
                             gemini_verdict_error=gemini_error)
                _db_update_batch_outcome(sid, "verdict_reached")
                report_path = _db_report(sid)
                verdict_obj["_report_path"] = report_path
        except Exception as e:
            print(f"[flow_controller] verdict logging/report failed: {e}")
            import traceback
            traceback.print_exc()

    return _evt("verdict", verdict=verdict_obj)


# ─────────────────────────────────────────────────────────────────────────────
# Batch progression
# ─────────────────────────────────────────────────────────────────────────────

def should_skip_batch(loan_type: str, batch: int, applicant_data: dict) -> bool:
    """
    Decide whether a batch should be skipped entirely.

    Skip conditions:
        EL batch 4  — skipped if loan_amount <= collateral_required_above
    """
    if loan_type == "education_loan" and batch == 4:
        threshold = EL_CONFIG["product_limits"]["collateral_required_above"]
        amount = applicant_data.get("loan_amount", 0)
        if amount <= threshold:
            # No collateral needed; set default values so rules don't skip
            applicant_data.setdefault("co_applicant", {})["collateral_offered"] = False
            return True

    return False


def get_next_batch(loan_type: str, current_batch: int, applicant_data: dict) -> int | None:
    """
    Return the next batch number to present (skipping empty batches).
    Returns None when all batches are done (time for final verdict).
    """
    max_batch = BATCH_COUNT.get(loan_type, 5)
    candidate = current_batch + 1
    while candidate <= max_batch:
        if not should_skip_batch(loan_type, candidate, applicant_data):
            return candidate
        # Log the skipped batch so the report shows it
        _log_batch(applicant_data, candidate, loan_type, [], None, 0, "skipped")
        candidate += 1
    return None  # all batches done


def get_next_question(
    loan_type: str,
    batch: int,
    current_question_index: int,
    applicant_data: dict,
) -> dict | None:
    """
    Return the next QuestionDefinition to show within the current batch,
    or None if the batch is complete.
    """
    questions = get_active_questions_for_batch(loan_type, batch, applicant_data)
    if current_question_index < len(questions):
        return questions[current_question_index]
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Main orchestrator — process a single answer and return next action
# ─────────────────────────────────────────────────────────────────────────────

def process_answer(
    loan_type: str,
    batch: int,
    question_index: int,
    question: dict,
    answer_value,
    applicant_data: dict,
    all_rule_results: list,
) -> dict:
    """
    The main entry point called by app.py after the user submits an answer.

    1. Store the answer.
    2. Run mid-batch checks (if applicable).
    3. If more questions remain in the batch → return ask_question event.
    4. If batch is complete → run derived calcs → evaluate rules → return event.
    5. If all batches done → return verdict event.

    Returns a FlowEvent dict.
    """
    # 1. Store answer
    store_answer(question, answer_value, applicant_data)
    _safe_log_answer(applicant_data, question, batch, answer_value, str(answer_value))

    # 2. Mid-batch check
    mid = check_mid_batch(loan_type, question["id"], applicant_data, batch, all_rule_results)
    if mid is not None:
        return mid

    # 3. Check for next question in this batch
    next_idx = question_index + 1
    next_q = get_next_question(loan_type, batch, next_idx, applicant_data)
    if next_q is not None:
        return _evt(
            "ask_question",
            question=next_q,
            question_index=next_idx,
            batch=batch,
            batch_label=get_batch_label(loan_type, batch),
            progress_current=batch,
            progress_total=BATCH_COUNT.get(loan_type, 5),
        )

    # 4. Batch complete — run derived calcs then rules
    config = get_config(loan_type)
    run_derived_calculations(loan_type, batch, applicant_data, config)
    eval_event = evaluate_after_batch(loan_type, batch, applicant_data, all_rule_results)

    if eval_event["type"] != "batch_complete":
        return eval_event

    # 5. Advance to next batch
    next_batch = get_next_batch(loan_type, batch, applicant_data)
    if next_batch is None:
        # All batches done → final verdict
        return compute_verdict(loan_type, all_rule_results, applicant_data)

    # Start new batch
    first_q = get_next_question(loan_type, next_batch, 0, applicant_data)
    if first_q is None:
        # Edge case: batch has no active questions (all conditions unmet)
        # Run calcs/rules for the empty batch, then recurse
        run_derived_calculations(loan_type, next_batch, applicant_data, config)
        eval2 = evaluate_after_batch(loan_type, next_batch, applicant_data, all_rule_results)
        if eval2["type"] != "batch_complete":
            return eval2
        further = get_next_batch(loan_type, next_batch, applicant_data)
        if further is None:
            return compute_verdict(loan_type, all_rule_results, applicant_data)
        first_q = get_next_question(loan_type, further, 0, applicant_data)
        next_batch = further

    return _evt(
        "ask_question",
        question=first_q,
        question_index=0,
        batch=next_batch,
        batch_label=get_batch_label(loan_type, next_batch),
        progress_current=next_batch,
        progress_total=BATCH_COUNT.get(loan_type, 5),
    )


def start_opening_batch(loan_type: str, applicant_data: dict) -> dict:
    """
    Begin the conversation by returning the first question of batch 0 (opening).
    Called after loan type selection.
    """
    first_q = get_next_question(loan_type, 0, 0, applicant_data)
    if first_q is None:
        return _evt("conversation_ended")
    return _evt(
        "ask_question",
        question=first_q,
        question_index=0,
        batch=0,
        batch_label=None,  # no progress bar for batch 0
        progress_current=0,
        progress_total=BATCH_COUNT.get(loan_type, 5),
    )
