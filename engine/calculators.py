"""
Pure derived-value calculations for the rules engine.
All functions are stateless — they take explicit numeric arguments and return a value.
No imports from other project modules.
"""

from datetime import date
from dateutil.relativedelta import relativedelta


# ─────────────────────────────────────────────
# Personal Loan derived calculations
# ─────────────────────────────────────────────

def compute_foir(existing_emis: float, income: float) -> float:
    """
    Fixed Obligation to Income Ratio.
    Returns a decimal (e.g. 0.45 = 45%).
    """
    if income <= 0:
        return 1.0
    return existing_emis / income


def compute_proposed_emi(amount: float, tenure_months: int, rate_pa: float) -> float:
    """
    Standard reducing-balance EMI formula.
    rate_pa: annual interest rate as decimal (e.g. 0.14 for 14%)
    Returns monthly EMI amount.
    """
    if tenure_months <= 0 or amount <= 0:
        return 0.0
    r = rate_pa / 12  # monthly rate
    if r == 0:
        return amount / tenure_months
    emi = amount * r * (1 + r) ** tenure_months / ((1 + r) ** tenure_months - 1)
    return round(emi, 2)


def compute_loan_to_income_ratio(amount: float, monthly_income: float) -> float:
    """
    Loan amount divided by annual net income.
    Returns a ratio (e.g. 10 means 10× annual income).
    """
    if monthly_income <= 0:
        return float("inf")
    annual_income = monthly_income * 12
    return amount / annual_income


def compute_age_at_maturity(dob: str, tenure_months: int) -> float:
    """
    Returns applicant's age (in years) when the loan would be fully repaid.
    dob: ISO date string 'YYYY-MM-DD'
    """
    try:
        birth = date.fromisoformat(dob)
        maturity = date.today() + relativedelta(months=tenure_months)
        diff = relativedelta(maturity, birth)
        return diff.years + diff.months / 12
    except Exception:
        return 0.0


def compute_total_obligations_ratio(existing_emis: float, proposed_emi: float, income: float) -> float:
    """
    (Existing EMIs + proposed EMI) / income.
    Returns a decimal.
    """
    if income <= 0:
        return 1.0
    return (existing_emis + proposed_emi) / income


# ─────────────────────────────────────────────
# Education Loan derived calculations
# ─────────────────────────────────────────────

def compute_coapplicant_foir(existing_emis: float, income: float) -> float:
    """Co-applicant FOIR. Returns decimal."""
    if income <= 0:
        return 1.0
    return existing_emis / income


def compute_effective_tenure_el(course_months: int, grace_months: int) -> int:
    """
    Effective total loan tenure for EL.
    Repayment tenure = course_months + grace_months.
    """
    return course_months + grace_months


def compute_proposed_emi_el(amount: float, repayment_tenure_months: int, rate_pa: float) -> float:
    """
    EMI after moratorium ends. Uses post-moratorium repayment tenure only.
    During moratorium, only simple interest accrues — EMI is not paid.
    rate_pa: annual interest rate as decimal (e.g. 0.11 for 11%)
    """
    return compute_proposed_emi(amount, repayment_tenure_months, rate_pa)


def compute_loan_to_course_fee_ratio(amount: float, total_fee: float) -> float:
    """
    Requested loan amount / total course fee.
    Returns a decimal (e.g. 1.0 = 100% of course fee).
    """
    if total_fee <= 0:
        return float("inf")
    return amount / total_fee


def compute_coapplicant_age_at_repayment(dob: str, course_months: int, grace_months: int) -> float:
    """
    Co-applicant's age when loan repayment begins (after moratorium ends).
    dob: ISO date string 'YYYY-MM-DD'
    """
    try:
        birth = date.fromisoformat(dob)
        repayment_start = date.today() + relativedelta(months=(course_months + grace_months))
        diff = relativedelta(repayment_start, birth)
        return diff.years + diff.months / 12
    except Exception:
        return 0.0


def compute_coapplicant_current_age(dob: str) -> float:
    """
    Co-applicant's current age in years.
    dob: ISO date string 'YYYY-MM-DD'
    """
    try:
        birth = date.fromisoformat(dob)
        diff = relativedelta(date.today(), birth)
        return diff.years + diff.months / 12
    except Exception:
        return 0.0


def compute_student_age(dob: str) -> float:
    """
    Student's current age in years.
    dob: ISO date string 'YYYY-MM-DD'
    """
    try:
        birth = date.fromisoformat(dob)
        diff = relativedelta(date.today(), birth)
        return diff.years + diff.months / 12
    except Exception:
        return 0.0


def compute_el_total_obligations_ratio(
    existing_emis: float, proposed_emi: float, income: float
) -> float:
    """
    EL post-moratorium: (co-applicant existing EMIs + proposed EMI) / income.
    """
    if income <= 0:
        return 1.0
    return (existing_emis + proposed_emi) / income
