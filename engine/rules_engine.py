"""
Rules engine — pure Python, zero knowledge of UI or conversation state.
Receives applicant_data dict + config dict + list of rule IDs to evaluate.
Returns list of RuleResult dicts and can compute a final VerdictObject.
"""

from engine.calculators import (
    compute_foir,
    compute_proposed_emi,
    compute_loan_to_income_ratio,
    compute_age_at_maturity,
    compute_total_obligations_ratio,
    compute_coapplicant_foir,
    compute_effective_tenure_el,
    compute_proposed_emi_el,
    compute_loan_to_course_fee_ratio,
    compute_coapplicant_age_at_repayment,
    compute_coapplicant_current_age,
    compute_student_age,
    compute_el_total_obligations_ratio,
)


# ─────────────────────────────────────────────
# Helper
# ─────────────────────────────────────────────

def _result(rule_id: str, tier: int, outcome: str, points: int, message: str = None) -> dict:
    return {
        "rule_id": rule_id,
        "tier": tier,
        "outcome": outcome,       # "pass" | "borderline" | "fail" | "hard_reject" | "skipped" | "suggestion"
        "penalty_points": points,
        "message": message,
    }


def _skip(rule_id: str) -> dict:
    return _result(rule_id, 0, "skipped", 0)


# ─────────────────────────────────────────────────────────────────────────────
# PERSONAL LOAN — TIER 1 RULES
# ─────────────────────────────────────────────────────────────────────────────

def _check_pl_t1_01(data: dict, config: dict) -> dict:
    """Age range: 21 ≤ age ≤ 58"""
    dob = data.get("dob")
    if not dob:
        return _skip("PL-T1-01")
    age = compute_student_age(dob)
    min_age = config["tier1_rules"]["min_age"]
    max_age = config["tier1_rules"]["max_age"]
    if min_age <= age <= max_age:
        return _result("PL-T1-01", 1, "pass", 0)
    return _result("PL-T1-01", 1, "fail", 0)


def _check_pl_t1_02(data: dict, config: dict) -> dict:
    """Employment status: salaried / self-employed / business owner"""
    emp = data.get("employment_type")
    if not emp:
        return _skip("PL-T1-02")
    if emp in ("salaried", "self_employed", "business_owner"):
        return _result("PL-T1-02", 1, "pass", 0)
    return _result("PL-T1-02", 1, "fail", 0)


def _check_pl_t1_03(data: dict, config: dict) -> dict:
    """Minimum income — salaried: ≥ ₹20,000"""
    if data.get("employment_type") != "salaried":
        return _skip("PL-T1-03")
    income = data.get("net_monthly_salary")
    if income is None:
        return _skip("PL-T1-03")
    if income >= config["tier1_rules"]["min_salary_salaried"]:
        return _result("PL-T1-03", 1, "pass", 0)
    return _result("PL-T1-03", 1, "fail", 0)


def _check_pl_t1_04(data: dict, config: dict) -> dict:
    """Minimum income — self-employed: ≥ ₹25,000"""
    if data.get("employment_type") not in ("self_employed", "business_owner"):
        return _skip("PL-T1-04")
    income = data.get("monthly_net_income_se")
    if income is None:
        return _skip("PL-T1-04")
    if income >= config["tier1_rules"]["min_income_self_employed"]:
        return _result("PL-T1-04", 1, "pass", 0)
    return _result("PL-T1-04", 1, "fail", 0)


def _check_pl_t1_05(data: dict, config: dict) -> dict:
    """CIBIL score floor: ≥ 650"""
    score = data.get("cibil_score")
    if score is None:
        return _skip("PL-T1-05")
    if score >= config["tier1_rules"]["min_cibil_floor"]:
        return _result("PL-T1-05", 1, "pass", 0)
    return _result("PL-T1-05", 1, "fail", 0)


def _check_pl_t1_06(data: dict, config: dict) -> dict:
    """No active NPA"""
    npa = data.get("has_npa_or_writeoff")
    if npa is None:
        return _skip("PL-T1-06")
    # This question combines NPA + write-off; NPA check is "any default/writeoff/settlement"
    # The user answers "have you ever had a loan marked defaulted/written off/settled"
    # We distinguish: has_npa = active NPA, has_writeoff = write-off/settlement
    has_npa = data.get("has_active_npa", False)
    if npa is True or has_npa is True:
        return _result("PL-T1-06", 1, "fail", 0)
    return _result("PL-T1-06", 1, "pass", 0)


def _check_pl_t1_07(data: dict, config: dict) -> dict:
    """No loan write-off or settlement"""
    npa = data.get("has_npa_or_writeoff")
    if npa is None:
        return _skip("PL-T1-07")
    if npa is True:
        return _result("PL-T1-07", 1, "fail", 0)
    return _result("PL-T1-07", 1, "pass", 0)


def _check_pl_t1_08(data: dict, config: dict) -> dict:
    """Indian residency"""
    resident = data.get("is_indian_resident")
    if resident is None:
        return _skip("PL-T1-08")
    if resident is True:
        return _result("PL-T1-08", 1, "pass", 0)
    return _result("PL-T1-08", 1, "fail", 0)


def _check_pl_t1_09(data: dict, config: dict) -> dict:
    """Minimum loan amount: ≥ ₹50,000"""
    amount = data.get("loan_amount")
    if amount is None:
        return _skip("PL-T1-09")
    if amount >= config["product_limits"]["min_amount"]:
        return _result("PL-T1-09", 1, "pass", 0)
    return _result("PL-T1-09", 1, "fail", 0)


def _check_pl_t1_10(data: dict, config: dict) -> dict:
    """Maximum loan amount: ≤ ₹40,00,000"""
    amount = data.get("loan_amount")
    if amount is None:
        return _skip("PL-T1-10")
    if amount <= config["product_limits"]["max_amount"]:
        return _result("PL-T1-10", 1, "pass", 0)
    return _result("PL-T1-10", 1, "fail", 0)


def _check_pl_t1_itr(data: dict, config: dict) -> dict:
    """ITR filed for last 2 financial years (mandatory)"""
    itr = data.get("itr_filed")
    if itr is None:
        return _skip("PL-T1-ITR")
    if itr is True:
        return _result("PL-T1-ITR", 1, "pass", 0)
    return _result("PL-T1-ITR", 1, "fail", 0)


# ─────────────────────────────────────────────────────────────────────────────
# PERSONAL LOAN — TIER 2 RULES
# ─────────────────────────────────────────────────────────────────────────────

def _check_pl_t2_01(data: dict, config: dict) -> dict:
    """FOIR: existing EMIs / income ≤ 55%. Borderline 50–55%."""
    foir = data.get("_foir")
    if foir is None:
        return _skip("PL-T2-01")
    pts = config["penalty_points"]
    t2 = config["tier2_rules"]
    if foir < t2["foir_borderline"]:
        return _result("PL-T2-01", 2, "pass", 0)
    if foir <= t2["max_foir"]:
        return _result("PL-T2-01", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-01", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_02(data: dict, config: dict) -> dict:
    """Proposed EMI fit: existing + proposed ≤ 55% of income."""
    ratio = data.get("_total_obligations_ratio")
    if ratio is None:
        return _skip("PL-T2-02")
    pts = config["penalty_points"]
    max_ratio = config["tier2_rules"]["max_foir"]  # same 55% threshold for PL
    if ratio <= max_ratio:
        return _result("PL-T2-02", 2, "pass", 0)
    # borderline = within 5% over threshold
    if ratio <= max_ratio + 0.05:
        return _result("PL-T2-02", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-02", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_03(data: dict, config: dict) -> dict:
    """CIBIL range: ≥ 700 for clean approval. 650–699 = borderline."""
    score = data.get("cibil_score")
    if score is None:
        return _skip("PL-T2-03")
    pts = config["penalty_points"]
    min_clean = config["tier2_rules"]["min_cibil_clean"]
    min_floor = config["tier1_rules"]["min_cibil_floor"]
    if score >= min_clean:
        return _result("PL-T2-03", 2, "pass", 0)
    if score >= min_floor:
        return _result("PL-T2-03", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-03", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_04(data: dict, config: dict) -> dict:
    """Employment tenure (salaried): ≥ 6 months. 3–6 months = borderline."""
    if data.get("employment_type") != "salaried":
        return _skip("PL-T2-04")
    tenure = data.get("current_employer_tenure")
    if not tenure:
        return _skip("PL-T2-04")
    pts = config["penalty_points"]
    # tenure values: "less_than_3m", "3_6_months", "6_12_months", "1_2_years", "2_plus_years"
    if tenure in ("6_12_months", "1_2_years", "2_plus_years"):
        return _result("PL-T2-04", 2, "pass", 0)
    if tenure == "3_6_months":
        return _result("PL-T2-04", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-04", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_05(data: dict, config: dict) -> dict:
    """Total work experience: ≥ 2 years. 1–2 years = borderline."""
    if data.get("employment_type") != "salaried":
        return _skip("PL-T2-05")
    exp = data.get("total_work_experience")
    if not exp:
        return _skip("PL-T2-05")
    pts = config["penalty_points"]
    # values: "less_than_1_year", "1_2_years", "2_5_years", "5_plus_years"
    if exp in ("2_5_years", "5_plus_years"):
        return _result("PL-T2-05", 2, "pass", 0)
    if exp == "1_2_years":
        return _result("PL-T2-05", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-05", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_06(data: dict, config: dict) -> dict:
    """Business vintage (self-employed): ≥ 2 years. 1–2 years = borderline."""
    if data.get("employment_type") not in ("self_employed", "business_owner"):
        return _skip("PL-T2-06")
    vintage = data.get("business_vintage")
    if not vintage:
        return _skip("PL-T2-06")
    pts = config["penalty_points"]
    # values: "less_than_1_year", "1_2_years", "2_3_years", "3_plus_years"
    if vintage in ("2_3_years", "3_plus_years"):
        return _result("PL-T2-06", 2, "pass", 0)
    if vintage == "1_2_years":
        return _result("PL-T2-06", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-06", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_07(data: dict, config: dict) -> dict:
    """Salary consistency: variation ≤ 20%."""
    consistency = data.get("salary_consistency") or data.get("income_consistency_se")
    if not consistency:
        return _skip("PL-T2-07")
    pts = config["penalty_points"]
    # values: "consistent", "minor_under_20", "major_over_20"
    if consistency in ("consistent", "minor_under_20"):
        return _result("PL-T2-07", 2, "pass", 0)
    return _result("PL-T2-07", 2, "borderline", pts["tier2_borderline"])


def _check_pl_t2_08(data: dict, config: dict) -> dict:
    """EMI bounce history: none in last 6 months."""
    bounce = data.get("emi_bounce_history")
    if bounce is None:
        return _skip("PL-T2-08")
    pts = config["penalty_points"]
    if bounce == "no":
        return _result("PL-T2-08", 2, "pass", 0)
    if bounce == "once":
        return _result("PL-T2-08", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-08", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_09(data: dict, config: dict) -> dict:
    """Loan-to-income ratio: ≤ 10×. 10–12× = borderline. >12× = fail."""
    lti = data.get("_loan_to_income_ratio")
    if lti is None:
        return _skip("PL-T2-09")
    pts = config["penalty_points"]
    t2 = config["tier2_rules"]
    if lti <= t2["max_loan_to_income_ratio"]:
        return _result("PL-T2-09", 2, "pass", 0)
    if lti <= t2["lti_borderline"]:
        return _result("PL-T2-09", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-09", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_10(data: dict, config: dict) -> dict:
    """Requested tenure: 12–60 months."""
    tenure = data.get("tenure_months")
    if tenure is None:
        return _skip("PL-T2-10")
    pts = config["penalty_points"]
    min_t = config["product_limits"]["min_tenure_months"]
    max_t = config["product_limits"]["max_tenure_months"]
    if min_t <= tenure <= max_t:
        return _result("PL-T2-10", 2, "pass", 0)
    return _result("PL-T2-10", 2, "borderline", pts["tier2_borderline"])


def _check_pl_t2_11(data: dict, config: dict) -> dict:
    """Existing active loans: ≤ 3. 4 = borderline. 5+ = fail."""
    has_loans = data.get("has_active_loans")
    if has_loans is None:
        return _skip("PL-T2-11")
    if has_loans is False:
        return _result("PL-T2-11", 2, "pass", 0)
    count = data.get("active_loan_count", 0)
    pts = config["penalty_points"]
    t2 = config["tier2_rules"]
    if count <= t2["max_active_loans"]:
        return _result("PL-T2-11", 2, "pass", 0)
    if count <= t2["active_loans_borderline"]:
        return _result("PL-T2-11", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-11", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_12(data: dict, config: dict) -> dict:
    """Credit enquiries: ≤ 3 in last 6 months. 4–5 = borderline. 6+ = fail."""
    enquiries = data.get("credit_enquiries_6m")
    if not enquiries:
        return _skip("PL-T2-12")
    pts = config["penalty_points"]
    t2 = config["tier2_rules"]
    # values: "none", "1_2_times", "3_4_times", "5_or_more"
    count_map = {"none": 0, "1_2_times": 2, "3_4_times": 4, "5_or_more": 6}
    count = count_map.get(enquiries, 0)
    if count <= t2["max_credit_enquiries_6m"]:
        return _result("PL-T2-12", 2, "pass", 0)
    if count <= t2["enquiries_borderline"]:
        return _result("PL-T2-12", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-12", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_13(data: dict, config: dict) -> dict:
    """Credit card utilisation: ≤ 75%. 75–90% = borderline. >90% = fail."""
    has_cards = data.get("has_credit_cards")
    if has_cards is None:
        return _skip("PL-T2-13")
    if has_cards is False:
        return _result("PL-T2-13", 2, "pass", 0)
    utilisation = data.get("credit_card_utilisation")
    if not utilisation:
        return _skip("PL-T2-13")
    pts = config["penalty_points"]
    t2 = config["tier2_rules"]
    # values: "less_than_30", "30_75", "75_90", "more_than_90"
    if utilisation in ("less_than_30", "30_75"):
        return _result("PL-T2-13", 2, "pass", 0)
    if utilisation == "75_90":
        return _result("PL-T2-13", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-13", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_14(data: dict, config: dict) -> dict:
    """Employer category: Government/PSU/Large private = 0 pts. Small/startup = 1 pt."""
    employer_cat = data.get("employer_category") or data.get("business_category")
    if not employer_cat:
        return _skip("PL-T2-14")
    pts = config["penalty_points"]
    if employer_cat in ("government", "psu", "large_private"):
        return _result("PL-T2-14", 2, "pass", 0)
    if employer_cat in ("mid_size_private",):
        return _result("PL-T2-14", 2, "pass", 0)  # 0 pts per spec
    # small/startup or sole_proprietorship/freelancer
    return _result("PL-T2-14", 2, "borderline", pts["tier2_borderline"])


# ─────────────────────────────────────────────────────────────────────────────
# PERSONAL LOAN — TIER 3 RULES
# ─────────────────────────────────────────────────────────────────────────────

def _check_pl_t3_01(data: dict, config: dict) -> dict:
    """Rented + dependants ≥ 2 + income < ₹35,000"""
    residence = data.get("residence_type")
    dependants = data.get("dependants")
    emp_type = data.get("employment_type")
    income = data.get("net_monthly_salary") if emp_type == "salaried" else data.get("monthly_net_income_se")
    if residence is None or dependants is None or income is None:
        return _skip("PL-T3-01")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if (residence == "rented"
            and dependants >= t3["rented_dependants_min"]
            and income < t3["rented_dependants_income_threshold"]):
        return _result("PL-T3-01", 3, "fail", pts["tier3_triggered"])
    return _result("PL-T3-01", 3, "pass", 0)


def _check_pl_t3_02(data: dict, config: dict) -> dict:
    """Self-employed + vintage < 3 years + amount > ₹10,00,000"""
    emp = data.get("employment_type")
    if emp not in ("self_employed", "business_owner"):
        return _skip("PL-T3-02")
    vintage = data.get("business_vintage")
    amount = data.get("loan_amount")
    if not vintage or amount is None:
        return _skip("PL-T3-02")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    # vintage < 3 years: "less_than_1_year" or "1_2_years" or "2_3_years"
    short_vintage = vintage in ("less_than_1_year", "1_2_years", "2_3_years")
    if short_vintage and amount > t3["self_employed_high_amount_threshold"]:
        return _result("PL-T3-02", 3, "fail", pts["tier3_triggered"])
    return _result("PL-T3-02", 3, "pass", 0)


def _check_pl_t3_03(data: dict, config: dict) -> dict:
    """High loan amount > ₹15,00,000 AND CIBIL < 720"""
    amount = data.get("loan_amount")
    score = data.get("cibil_score")
    if amount is None or score is None:
        return _skip("PL-T3-03")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if amount > t3["high_loan_cibil_threshold"] and score < t3["high_loan_cibil_min_score"]:
        return _result("PL-T3-03", 3, "fail", pts["tier3_triggered"])
    return _result("PL-T3-03", 3, "pass", 0)


def _check_pl_t3_04(data: dict, config: dict) -> dict:
    """Thin credit file: history < 12 months AND no prior closed loan"""
    history = data.get("credit_history_length")
    if not history:
        return _skip("PL-T3-04")
    pts = config["penalty_points"]
    t3 = config["tier3_rules"]
    # values: "less_than_6m", "6_12_months", "1_3_years", "3_plus_years"
    thin = history in ("less_than_6m", "6_12_months")
    if thin:
        return _result("PL-T3-04", 3, "fail", pts["tier3_triggered"])
    return _result("PL-T3-04", 3, "pass", 0)


def _check_pl_t3_05(data: dict, config: dict) -> dict:
    """Recent job change + very low tenure — HARD REJECT"""
    emp = data.get("employment_type")
    if emp != "salaried":
        return _skip("PL-T3-05")
    tenure = data.get("current_employer_tenure")
    if not tenure:
        return _skip("PL-T3-05")
    # "less_than_3m" = current tenure < 3 months
    if tenure == "less_than_3m":
        return _result(
            "PL-T3-05", 3, "hard_reject", 0,
            "We require a minimum of 3 months at your current employer to process this application."
        )
    return _result("PL-T3-05", 3, "pass", 0)


def _check_pl_t3_06(data: dict, config: dict) -> dict:
    """High FOIR > 45% + rented + no owned property"""
    foir = data.get("_foir")
    residence = data.get("residence_type")
    owns_property = data.get("owns_other_property")
    if foir is None or residence is None:
        return _skip("PL-T3-06")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if (foir > t3["high_foir_rented_threshold"]
            and residence == "rented"
            and owns_property is False):
        return _result("PL-T3-06", 3, "fail", pts["tier3_triggered"])
    return _result("PL-T3-06", 3, "pass", 0)


def _check_pl_t3_07(data: dict, config: dict) -> dict:
    """Age > 52 + tenure > 36 months — bot suggests capping tenure"""
    dob = data.get("dob")
    tenure = data.get("tenure_months")
    if not dob or tenure is None:
        return _skip("PL-T3-07")
    t3 = config["tier3_rules"]
    age = compute_student_age(dob)
    if age > t3["age_tenure_max_age"] and tenure > t3["age_tenure_max_months"]:
        return _result(
            "PL-T3-07", 3, "suggestion", 0,
            f"We noticed that your requested tenure of {tenure} months extends beyond the typical repayment age. "
            f"We suggest reducing your tenure to {t3['age_tenure_max_months']} months."
        )
    return _result("PL-T3-07", 3, "pass", 0)


# ─────────────────────────────────────────────────────────────────────────────
# PERSONAL LOAN — ADDRESS RULES
# ─────────────────────────────────────────────────────────────────────────────

def _check_pl_t1_11(data: dict, config: dict) -> dict:
    """Address serviceability: city must be in InCred's serviceable locations."""
    city = data.get("city_of_residence")
    if not city:
        return _skip("PL-T1-11")
    serviceable = config["tier1_rules"].get("serviceable_cities", [])
    # Case-insensitive match
    city_lower = city.lower().strip()
    if any(c.lower() == city_lower for c in serviceable):
        return _result("PL-T1-11", 1, "pass", 0)
    return _result("PL-T1-11", 1, "fail", 0)


def _check_pl_t2_15(data: dict, config: dict) -> dict:
    """Address consistency: names/addresses from multiple uploaded documents should match."""
    doc_names = data.get("_doc_names", [])
    if len(doc_names) < 2:
        return _skip("PL-T2-15")
    pts = config["penalty_points"]
    # Simple check: all extracted names should share a common substring (first or last name)
    first = doc_names[0].lower().split()
    matches = True
    for name in doc_names[1:]:
        words = name.lower().split()
        if not any(w in first for w in words):
            matches = False
            break
    if matches:
        return _result("PL-T2-15", 2, "pass", 0)
    return _result("PL-T2-15", 2, "borderline", pts["tier2_borderline"])


def _check_pl_t2_16(data: dict, config: dict) -> dict:
    """Residency stability: how long at current address. <6m = fail, 6-12m = borderline."""
    duration = data.get("address_duration")
    if not duration:
        return _skip("PL-T2-16")
    pts = config["penalty_points"]
    # values: "less_than_6m", "6_12_months", "1_3_years", "3_plus_years"
    if duration in ("1_3_years", "3_plus_years"):
        return _result("PL-T2-16", 2, "pass", 0)
    if duration == "6_12_months":
        return _result("PL-T2-16", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-16", 2, "fail", pts["tier2_fail"])


def _check_pl_t2_17(data: dict, config: dict) -> dict:
    """Existing loan composition: all secured = 0, mixed = +1, all unsecured = +2."""
    loan_types = data.get("existing_loan_types", [])
    if not loan_types:
        return _skip("PL-T2-17")
    pts = config["penalty_points"]
    secured = {"home_loan", "car_loan", "education_loan", "business_loan"}
    unsecured = {"personal_loan", "credit_card_emi"}
    has_unsecured = any(t in unsecured for t in loan_types)
    typed = [t for t in loan_types if t != "other"]
    all_unsecured = typed and all(t in unsecured for t in typed)
    if all_unsecured:
        return _result("PL-T2-17", 2, "fail", pts["tier2_fail"])
    if has_unsecured:
        return _result("PL-T2-17", 2, "borderline", pts["tier2_borderline"])
    return _result("PL-T2-17", 2, "pass", 0)


def _check_pl_t2_18(data: dict, config: dict) -> dict:
    """Recent overdue payment history (30+ days overdue in last 2 years)."""
    history = data.get("recent_overdue_history")
    if not history:
        return _skip("PL-T2-18")
    t2 = config["tier2_rules"]
    mapping = {
        "no_overdue": ("pass", 0),
        "once_over_12m": ("borderline", t2.get("overdue_once_old_points", 1)),
        "once_within_12m": ("fail", t2.get("overdue_once_recent_points", 2)),
        "more_than_once": ("fail", t2.get("overdue_multiple_points", 2)),
        "not_sure": ("borderline", t2.get("overdue_not_sure_points", 1)),
    }
    outcome, points = mapping.get(history, ("pass", 0))
    return _result("PL-T2-18", 2, outcome, points)


# ─────────────────────────────────────────────────────────────────────────────
# EDUCATION LOAN — TIER 1 RULES
# ─────────────────────────────────────────────────────────────────────────────

def _d_student(data: dict) -> dict:
    return data.get("student", {})


def _d_co(data: dict) -> dict:
    return data.get("co_applicant", {})


def _check_el_t1_01(data: dict, config: dict) -> dict:
    """Student age: 16 ≤ age ≤ 35"""
    student = _d_student(data)
    dob = student.get("dob")
    if not dob:
        return _skip("EL-T1-01")
    age = compute_student_age(dob)
    t1 = config["tier1_rules"]
    if t1["min_student_age"] <= age <= t1["max_student_age"]:
        return _result("EL-T1-01", 1, "pass", 0)
    return _result("EL-T1-01", 1, "fail", 0)


def _check_el_t1_02(data: dict, config: dict) -> dict:
    """Admission confirmation"""
    student = _d_student(data)
    admitted = student.get("has_admission_offer")
    if admitted is None:
        return _skip("EL-T1-02")
    if admitted is True:
        return _result("EL-T1-02", 1, "pass", 0)
    return _result("EL-T1-02", 1, "fail", 0)


def _check_el_t1_03(data: dict, config: dict) -> dict:
    """Recognised institution (Unrecognised = immediate fail)"""
    student = _d_student(data)
    cat = student.get("institution_category")
    if not cat:
        return _skip("EL-T1-03")
    if cat == "unrecognised":
        return _result("EL-T1-03", 1, "fail", 0)
    return _result("EL-T1-03", 1, "pass", 0)


def _check_el_t1_04(data: dict, config: dict) -> dict:
    """Co-applicant mandatory"""
    co = _d_co(data)
    relationship = co.get("relationship") or data.get("co_applicant_relationship")
    if not relationship:
        return _skip("EL-T1-04")
    if relationship in ("father", "mother", "spouse", "legal_guardian", "other"):
        return _result("EL-T1-04", 1, "pass", 0)
    return _result("EL-T1-04", 1, "fail", 0)


def _check_el_t1_05(data: dict, config: dict) -> dict:
    """Co-applicant minimum income: ≥ ₹20,000"""
    co = _d_co(data)
    income = co.get("net_monthly_income")
    if income is None:
        return _skip("EL-T1-05")
    if income >= config["tier1_rules"]["min_coapplicant_income"]:
        return _result("EL-T1-05", 1, "pass", 0)
    return _result("EL-T1-05", 1, "fail", 0)


def _check_el_t1_06(data: dict, config: dict) -> dict:
    """Minimum loan amount: ≥ ₹50,000"""
    amount = data.get("loan_amount")
    if amount is None:
        return _skip("EL-T1-06")
    if amount >= config["product_limits"]["min_amount"]:
        return _result("EL-T1-06", 1, "pass", 0)
    return _result("EL-T1-06", 1, "fail", 0)


def _check_el_t1_07(data: dict, config: dict) -> dict:
    """Maximum loan amount: ≤ ₹50,00,000"""
    amount = data.get("loan_amount")
    if amount is None:
        return _skip("EL-T1-07")
    if amount <= config["product_limits"]["max_amount"]:
        return _result("EL-T1-07", 1, "pass", 0)
    return _result("EL-T1-07", 1, "fail", 0)


def _check_el_t1_08(data: dict, config: dict) -> dict:
    """Co-applicant CIBIL floor: ≥ 650"""
    co = _d_co(data)
    score = co.get("cibil_score")
    if score is None:
        return _skip("EL-T1-08")
    if score >= config["tier1_rules"]["min_cibil_floor"]:
        return _result("EL-T1-08", 1, "pass", 0)
    return _result("EL-T1-08", 1, "fail", 0)


def _check_el_t1_09(data: dict, config: dict) -> dict:
    """No active NPA on co-applicant"""
    co = _d_co(data)
    npa = co.get("has_npa_or_writeoff")
    if npa is None:
        return _skip("EL-T1-09")
    if npa is True:
        return _result("EL-T1-09", 1, "fail", 0)
    return _result("EL-T1-09", 1, "pass", 0)


def _check_el_t1_10(data: dict, config: dict) -> dict:
    """No write-off or settlement on co-applicant"""
    co = _d_co(data)
    writeoff = co.get("has_npa_or_writeoff")
    if writeoff is None:
        return _skip("EL-T1-10")
    if writeoff is True:
        return _result("EL-T1-10", 1, "fail", 0)
    return _result("EL-T1-10", 1, "pass", 0)


# ─────────────────────────────────────────────────────────────────────────────
# EDUCATION LOAN — TIER 2 RULES
# ─────────────────────────────────────────────────────────────────────────────

def _check_el_t2_01(data: dict, config: dict) -> dict:
    """Co-applicant FOIR: existing EMIs / income ≤ 50%. Borderline 45–50%."""
    co = _d_co(data)
    foir = co.get("_foir")
    if foir is None:
        return _skip("EL-T2-01")
    t2 = config["tier2_rules"]
    pts = config["penalty_points"]
    if foir < t2["foir_borderline"]:
        return _result("EL-T2-01", 2, "pass", 0)
    if foir <= t2["max_foir"]:
        return _result("EL-T2-01", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-01", 2, "fail", pts["tier2_fail"])


def _check_el_t2_02(data: dict, config: dict) -> dict:
    """Proposed EMI fit post moratorium: ≤ 55% of co-applicant income."""
    co = _d_co(data)
    ratio = co.get("_total_obligations_ratio")
    if ratio is None:
        return _skip("EL-T2-02")
    max_ratio = config["tier2_rules"]["max_post_moratorium_obligations"]
    pts = config["penalty_points"]
    if ratio <= max_ratio:
        return _result("EL-T2-02", 2, "pass", 0)
    if ratio <= max_ratio + 0.05:
        return _result("EL-T2-02", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-02", 2, "fail", pts["tier2_fail"])


def _check_el_t2_03(data: dict, config: dict) -> dict:
    """Co-applicant CIBIL range: ≥ 700. 650–699 = borderline."""
    co = _d_co(data)
    score = co.get("cibil_score")
    if score is None:
        return _skip("EL-T2-03")
    t2 = config["tier2_rules"]
    t1 = config["tier1_rules"]
    pts = config["penalty_points"]
    if score >= t2["min_cibil_clean"]:
        return _result("EL-T2-03", 2, "pass", 0)
    if score >= t1["min_cibil_floor"]:
        return _result("EL-T2-03", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-03", 2, "fail", pts["tier2_fail"])


def _check_el_t2_04(data: dict, config: dict) -> dict:
    """Co-applicant employment tenure: ≥ 2 years. 1–2 years = borderline."""
    co = _d_co(data)
    tenure = co.get("employment_tenure")
    if not tenure:
        return _skip("EL-T2-04")
    pts = config["penalty_points"]
    # values: "less_than_1_year", "1_2_years", "2_5_years", "5_plus_years", "retired_na"
    if tenure in ("2_5_years", "5_plus_years", "retired_na"):
        return _result("EL-T2-04", 2, "pass", 0)
    if tenure == "1_2_years":
        return _result("EL-T2-04", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-04", 2, "fail", pts["tier2_fail"])


def _check_el_t2_05(data: dict, config: dict) -> dict:
    """Institution tier: premier = 0 pts. Tier 2 = 0 pts. Tier 3/unranked = 1 pt."""
    student = _d_student(data)
    cat = student.get("institution_category")
    if not cat:
        return _skip("EL-T2-05")
    pts = config["penalty_points"]
    if cat in ("premier", "government", "top_private"):
        return _result("EL-T2-05", 2, "pass", 0)
    if cat == "mid_tier_private":
        return _result("EL-T2-05", 2, "pass", 0)  # Tier 2 = 0 pts per spec
    # Tier 3 / unranked
    return _result("EL-T2-05", 2, "borderline", pts["tier2_borderline"])


def _check_el_t2_06(data: dict, config: dict) -> dict:
    """Course employability: professional/technical = 0 pts. General degree = 1 pt."""
    student = _d_student(data)
    course = student.get("course_type")
    if not course:
        return _skip("EL-T2-06")
    pts = config["penalty_points"]
    professional = ("engineering", "medicine", "mba", "law", "diploma", "other_professional")
    if course in professional:
        return _result("EL-T2-06", 2, "pass", 0)
    return _result("EL-T2-06", 2, "borderline", pts["tier2_borderline"])


def _check_el_t2_07(data: dict, config: dict) -> dict:
    """Student academic record: ≥ 60%. 50–60% = borderline. <50% = fail."""
    student = _d_student(data)
    score = student.get("last_exam_score_bucket")
    if not score:
        return _skip("EL-T2-07")
    t2 = config["tier2_rules"]
    pts = config["penalty_points"]
    # values: "90_above", "75_90", "60_75", "50_60", "below_50"
    if score in ("90_above", "75_90", "60_75"):
        return _result("EL-T2-07", 2, "pass", 0)
    if score == "50_60":
        return _result("EL-T2-07", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-07", 2, "fail", pts["tier2_fail"])


def _check_el_t2_08(data: dict, config: dict) -> dict:
    """Collateral requirement: loan > ₹1.5 crore needs collateral."""
    amount = data.get("loan_amount")
    if amount is None:
        return _skip("EL-T2-08")
    threshold = config["product_limits"]["collateral_required_above"]
    if amount <= threshold:
        return _result("EL-T2-08", 2, "pass", 0)
    # Loan exceeds threshold — check if collateral was offered
    co = _d_co(data)
    collateral = co.get("collateral_offered")
    if collateral is None:
        return _skip("EL-T2-08")
    pts = config["penalty_points"]
    if collateral is True:
        return _result("EL-T2-08", 2, "pass", 0)
    return _result("EL-T2-08", 2, "fail", pts["tier2_fail"])


def _check_el_t2_09(data: dict, config: dict) -> dict:
    """Loan to course fee ratio: loan amount ≤ 100% of total course fee."""
    ratio = data.get("_loan_to_course_fee_ratio")
    if ratio is None:
        return _skip("EL-T2-09")
    pts = config["penalty_points"]
    if ratio <= 1.0:
        return _result("EL-T2-09", 2, "pass", 0)
    return _result("EL-T2-09", 2, "fail", pts["tier2_fail"])


def _check_el_t2_10(data: dict, config: dict) -> dict:
    """Co-applicant ITR filed for last 2 years."""
    co = _d_co(data)
    itr = co.get("itr_filed")
    if itr is None:
        return _skip("EL-T2-10")
    pts = config["penalty_points"]
    if itr is True:
        return _result("EL-T2-10", 2, "pass", 0)
    return _result("EL-T2-10", 2, "borderline", pts["tier2_borderline"])


def _check_el_t2_11(data: dict, config: dict) -> dict:
    """Course duration: 1–7 years. Outside = 1 pt."""
    student = _d_student(data)
    duration = student.get("course_duration_months", 0)
    if not duration:
        return _skip("EL-T2-11")
    t2 = config["tier2_rules"]
    pts = config["penalty_points"]
    duration_years = duration / 12
    if t2["min_course_duration_years"] <= duration_years <= t2["max_course_duration_years"]:
        return _result("EL-T2-11", 2, "pass", 0)
    return _result("EL-T2-11", 2, "borderline", pts["tier2_borderline"])


def _check_el_t2_12(data: dict, config: dict) -> dict:
    """Co-applicant existing loans: ≤ 3. 4 = borderline. 5+ = fail."""
    co = _d_co(data)
    has_loans = co.get("has_active_loans")
    if has_loans is None:
        return _skip("EL-T2-12")
    if has_loans is False:
        return _result("EL-T2-12", 2, "pass", 0)
    count = co.get("active_loan_count", 0)
    t2 = config["tier2_rules"]
    pts = config["penalty_points"]
    if count <= t2["max_active_loans_coapplicant"]:
        return _result("EL-T2-12", 2, "pass", 0)
    if count <= t2["active_loans_borderline"]:
        return _result("EL-T2-12", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-12", 2, "fail", pts["tier2_fail"])


def _check_el_t2_13(data: dict, config: dict) -> dict:
    """Co-applicant EMI bounce: none in last 6 months."""
    co = _d_co(data)
    bounce = co.get("emi_bounce_history")
    if bounce is None:
        return _skip("EL-T2-13")
    pts = config["penalty_points"]
    if bounce == "no":
        return _result("EL-T2-13", 2, "pass", 0)
    if bounce == "once":
        return _result("EL-T2-13", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-13", 2, "fail", pts["tier2_fail"])


# ─────────────────────────────────────────────────────────────────────────────
# EDUCATION LOAN — TIER 3 RULES
# ─────────────────────────────────────────────────────────────────────────────

def _check_el_t3_01(data: dict, config: dict) -> dict:
    """Large loan + no collateral + tier 3 institution"""
    amount = data.get("loan_amount")
    student = _d_student(data)
    co = _d_co(data)
    inst_cat = student.get("institution_category")
    collateral = co.get("collateral_offered")
    if amount is None or not inst_cat or collateral is None:
        return _skip("EL-T3-01")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if (amount > t3["large_loan_no_collateral_threshold"]
            and collateral is False
            and inst_cat in ("mid_tier_private", "unrecognised")):
        return _result("EL-T3-01", 3, "fail", pts["tier3_triggered"])
    return _result("EL-T3-01", 3, "pass", 0)


def _check_el_t3_02(data: dict, config: dict) -> dict:
    """Low co-applicant income + large loan"""
    co = _d_co(data)
    income = co.get("net_monthly_income")
    amount = data.get("loan_amount")
    if income is None or amount is None:
        return _skip("EL-T3-02")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if (income < t3["low_income_large_loan_income_threshold"]
            and amount > t3["low_income_large_loan_amount_threshold"]):
        return _result("EL-T3-02", 3, "fail", pts["tier3_triggered"])
    return _result("EL-T3-02", 3, "pass", 0)


def _check_el_t3_03(data: dict, config: dict) -> dict:
    """Overseas study + no collateral + high amount"""
    student = _d_student(data)
    co = _d_co(data)
    destination = student.get("study_destination")
    amount = data.get("loan_amount")
    collateral = co.get("collateral_offered")
    if not destination or amount is None or collateral is None:
        return _skip("EL-T3-03")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if (destination == "abroad"
            and amount > t3["overseas_no_collateral_threshold"]
            and collateral is False):
        return _result("EL-T3-03", 3, "fail", pts["tier3_triggered"])
    return _result("EL-T3-03", 3, "pass", 0)


def _check_el_t3_04(data: dict, config: dict) -> dict:
    """Low academic record + non-premier institution"""
    student = _d_student(data)
    score_bucket = student.get("last_exam_score_bucket")
    inst_cat = student.get("institution_category")
    if not score_bucket or not inst_cat:
        return _skip("EL-T3-04")
    pts = config["penalty_points"]
    low_score = score_bucket in ("50_60", "below_50")
    non_premier = inst_cat in ("mid_tier_private",)
    if low_score and non_premier:
        return _result("EL-T3-04", 3, "fail", pts["tier3_triggered"])
    return _result("EL-T3-04", 3, "pass", 0)


def _check_el_t3_05(data: dict, config: dict) -> dict:
    """Co-applicant near retirement + long course"""
    co = _d_co(data)
    student = _d_student(data)
    co_dob = co.get("dob")
    course_months = student.get("course_duration_months", 0)
    if not co_dob or not course_months:
        return _skip("EL-T3-05")
    grace = data.get("_grace_period_months", 12)
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    co_age_at_repayment = compute_coapplicant_age_at_repayment(co_dob, course_months, grace)
    course_years = course_months / 12
    co_current_age = compute_coapplicant_current_age(co_dob)
    if (co_current_age > t3["coapplicant_retirement_age_threshold"]
            and course_years > t3["long_course_threshold_years"]):
        return _result(
            "EL-T3-05", 3, "fail", pts["tier3_triggered"],
            f"The co-applicant (current age {co_current_age:.0f}) may reach retirement before "
            f"loan repayment begins at approximately age {co_age_at_repayment:.0f}."
        )
    return _result("EL-T3-05", 3, "pass", 0)


def _check_el_t3_06(data: dict, config: dict) -> dict:
    """High FOIR + no collateral"""
    co = _d_co(data)
    foir = co.get("_foir")
    collateral = co.get("collateral_offered")
    if foir is None or collateral is None:
        return _skip("EL-T3-06")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if foir > t3["high_foir_no_collateral_threshold"] and collateral is False:
        return _result("EL-T3-06", 3, "fail", pts["tier3_triggered"])
    return _result("EL-T3-06", 3, "pass", 0)


def _check_el_t3_07(data: dict, config: dict) -> dict:
    """Multiple dependants + borderline income + high FOIR"""
    co = _d_co(data)
    dependants = co.get("dependants")
    income = co.get("net_monthly_income")
    foir = co.get("_foir")
    if dependants is None or income is None or foir is None:
        return _skip("EL-T3-07")
    t3 = config["tier3_rules"]
    pts = config["penalty_points"]
    if (dependants >= t3["multiple_dependants_min"]
            and income < t3["multiple_dependants_income_threshold"]
            and foir > t3["multiple_dependants_foir_threshold"]):
        return _result("EL-T3-07", 3, "fail", pts["tier3_triggered"])
    return _result("EL-T3-07", 3, "pass", 0)


# ─────────────────────────────────────────────────────────────────────────────
# EDUCATION LOAN — ADDRESS RULES
# ─────────────────────────────────────────────────────────────────────────────

def _check_el_t1_11(data: dict, config: dict) -> dict:
    """Address serviceability: co-applicant city must be in serviceable locations."""
    co = _d_co(data)
    city = co.get("city_of_residence")
    if not city:
        return _skip("EL-T1-11")
    serviceable = config["tier1_rules"].get("serviceable_cities", [])
    city_lower = city.lower().strip()
    if any(c.lower() == city_lower for c in serviceable):
        return _result("EL-T1-11", 1, "pass", 0)
    return _result("EL-T1-11", 1, "fail", 0)


def _check_el_t2_14(data: dict, config: dict) -> dict:
    """Address consistency: names from multiple uploaded co-applicant documents should match."""
    co = _d_co(data)
    doc_names = co.get("_doc_names", [])
    if len(doc_names) < 2:
        return _skip("EL-T2-14")
    pts = config["penalty_points"]
    first = doc_names[0].lower().split()
    matches = True
    for name in doc_names[1:]:
        words = name.lower().split()
        if not any(w in first for w in words):
            matches = False
            break
    if matches:
        return _result("EL-T2-14", 2, "pass", 0)
    return _result("EL-T2-14", 2, "borderline", pts["tier2_borderline"])


def _check_el_t2_15(data: dict, config: dict) -> dict:
    """Co-applicant residency stability: <6m = fail, 6-12m = borderline."""
    co = _d_co(data)
    duration = co.get("address_duration")
    if not duration:
        return _skip("EL-T2-15")
    pts = config["penalty_points"]
    if duration in ("1_3_years", "3_plus_years"):
        return _result("EL-T2-15", 2, "pass", 0)
    if duration == "6_12_months":
        return _result("EL-T2-15", 2, "borderline", pts["tier2_borderline"])
    return _result("EL-T2-15", 2, "fail", pts["tier2_fail"])


def _check_el_t2_16(data: dict, config: dict) -> dict:
    """Post-degree repayment support. Can award NEGATIVE points (-1) for strong signals."""
    student = _d_student(data)
    context = student.get("student_employment_context", [])
    if not context:
        return _skip("EL-T2-16")
    t2 = config["tier2_rules"]
    strong = {"placement_guarantee", "family_business"}
    has_strong = any(s in strong for s in context)
    has_scholarship = "scholarship_25pct" in context
    has_none = "none_of_above" in context

    if has_strong or has_scholarship:
        pts = t2.get("placement_guarantee_points", -1)
        return _result("EL-T2-16", 2, "pass", pts)

    inst = student.get("institution_category", "")
    course = student.get("course_type", "")
    non_premier = inst not in ("premier", "government", "top_private")
    general = course in ("general_degree",)
    if has_none and non_premier and general:
        return _result("EL-T2-16", 2, "borderline", t2.get("no_support_non_premier_general_points", 1))
    return _result("EL-T2-16", 2, "pass", 0)


# ─────────────────────────────────────────────────────────────────────────────
# DISPATCH TABLE
# ─────────────────────────────────────────────────────────────────────────────

RULE_DISPATCH = {
    # Personal Loan — Tier 1
    "PL-T1-01": _check_pl_t1_01,
    "PL-T1-02": _check_pl_t1_02,
    "PL-T1-03": _check_pl_t1_03,
    "PL-T1-04": _check_pl_t1_04,
    "PL-T1-05": _check_pl_t1_05,
    "PL-T1-06": _check_pl_t1_06,
    "PL-T1-07": _check_pl_t1_07,
    "PL-T1-08": _check_pl_t1_08,
    "PL-T1-09": _check_pl_t1_09,
    "PL-T1-10": _check_pl_t1_10,
    "PL-T1-ITR": _check_pl_t1_itr,
    "PL-T1-11": _check_pl_t1_11,
    # Personal Loan — Tier 2
    "PL-T2-01": _check_pl_t2_01,
    "PL-T2-02": _check_pl_t2_02,
    "PL-T2-03": _check_pl_t2_03,
    "PL-T2-04": _check_pl_t2_04,
    "PL-T2-05": _check_pl_t2_05,
    "PL-T2-06": _check_pl_t2_06,
    "PL-T2-07": _check_pl_t2_07,
    "PL-T2-08": _check_pl_t2_08,
    "PL-T2-09": _check_pl_t2_09,
    "PL-T2-10": _check_pl_t2_10,
    "PL-T2-11": _check_pl_t2_11,
    "PL-T2-12": _check_pl_t2_12,
    "PL-T2-13": _check_pl_t2_13,
    "PL-T2-14": _check_pl_t2_14,
    "PL-T2-15": _check_pl_t2_15,
    "PL-T2-16": _check_pl_t2_16,
    "PL-T2-17": _check_pl_t2_17,
    "PL-T2-18": _check_pl_t2_18,
    # Personal Loan — Tier 3
    "PL-T3-01": _check_pl_t3_01,
    "PL-T3-02": _check_pl_t3_02,
    "PL-T3-03": _check_pl_t3_03,
    "PL-T3-04": _check_pl_t3_04,
    "PL-T3-05": _check_pl_t3_05,
    "PL-T3-06": _check_pl_t3_06,
    "PL-T3-07": _check_pl_t3_07,
    # Education Loan — Tier 1
    "EL-T1-01": _check_el_t1_01,
    "EL-T1-02": _check_el_t1_02,
    "EL-T1-03": _check_el_t1_03,
    "EL-T1-04": _check_el_t1_04,
    "EL-T1-05": _check_el_t1_05,
    "EL-T1-06": _check_el_t1_06,
    "EL-T1-07": _check_el_t1_07,
    "EL-T1-08": _check_el_t1_08,
    "EL-T1-09": _check_el_t1_09,
    "EL-T1-10": _check_el_t1_10,
    "EL-T1-11": _check_el_t1_11,
    # Education Loan — Tier 2
    "EL-T2-01": _check_el_t2_01,
    "EL-T2-02": _check_el_t2_02,
    "EL-T2-03": _check_el_t2_03,
    "EL-T2-04": _check_el_t2_04,
    "EL-T2-05": _check_el_t2_05,
    "EL-T2-06": _check_el_t2_06,
    "EL-T2-07": _check_el_t2_07,
    "EL-T2-08": _check_el_t2_08,
    "EL-T2-09": _check_el_t2_09,
    "EL-T2-10": _check_el_t2_10,
    "EL-T2-11": _check_el_t2_11,
    "EL-T2-12": _check_el_t2_12,
    "EL-T2-13": _check_el_t2_13,
    "EL-T2-14": _check_el_t2_14,
    "EL-T2-15": _check_el_t2_15,
    "EL-T2-16": _check_el_t2_16,
    # Education Loan — Tier 3
    "EL-T3-01": _check_el_t3_01,
    "EL-T3-02": _check_el_t3_02,
    "EL-T3-03": _check_el_t3_03,
    "EL-T3-04": _check_el_t3_04,
    "EL-T3-05": _check_el_t3_05,
    "EL-T3-06": _check_el_t3_06,
    "EL-T3-07": _check_el_t3_07,
}


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC API
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_rules(applicant_data: dict, config: dict, rule_ids: list) -> list:
    """
    Evaluate a specific list of rule IDs against the current applicant data.
    Returns one RuleResult dict per rule.
    Skips rules whose required data is not yet present (returns outcome="skipped").
    """
    results = []
    for rule_id in rule_ids:
        fn = RULE_DISPATCH.get(rule_id)
        if fn is None:
            continue
        try:
            result = fn(applicant_data, config)
        except Exception as e:
            result = _result(rule_id, 0, "skipped", 0, f"Error: {e}")
        results.append(result)
    return results


def get_tier1_failure(rule_results: list) -> dict | None:
    """
    Returns the first RuleResult with tier=1 and outcome in ('fail', 'hard_reject').
    Returns None if all Tier 1 rules passed.
    """
    for r in rule_results:
        if r["tier"] == 1 and r["outcome"] in ("fail", "hard_reject"):
            return r
    return None


def get_hard_reject(rule_results: list) -> dict | None:
    """
    Returns the first RuleResult with outcome='hard_reject' (any tier).
    Used to catch PL-T3-05.
    """
    for r in rule_results:
        if r["outcome"] == "hard_reject":
            return r
    return None


def get_suggestion(rule_results: list) -> dict | None:
    """Returns the first RuleResult with outcome='suggestion' (PL-T3-07)."""
    for r in rule_results:
        if r["outcome"] == "suggestion":
            return r
    return None


def compute_final_verdict(rule_results: list, config: dict, messages: dict, loan_type: str) -> dict:
    """
    Aggregates all RuleResult objects collected across all batches.
    Sums penalty points. Applies verdict thresholds. Looks up messages.
    Returns a VerdictObject dict.
    """
    total_points = sum(r["penalty_points"] for r in rule_results)
    total_points = max(0, total_points)  # Negative points cannot push below zero
    thresholds = config["verdict_thresholds"]
    loan_messages = messages.get(loan_type, {})

    # Collect failed rule IDs (non-zero points)
    failed_rule_ids = [
        r["rule_id"] for r in rule_results
        if r["penalty_points"] > 0 and r["outcome"] not in ("skipped",)
    ]

    # Look up human-readable reason texts for each failed rule
    reasons_map = loan_messages.get("tier2_3_rejection_reasons", {})
    failed_reasons_readable = [
        reasons_map[rid] for rid in failed_rule_ids if rid in reasons_map
    ]

    if total_points <= thresholds["approved_max_points"]:
        verdict = "approved"
        main_message = loan_messages.get("approved", "Congratulations! You appear eligible.")
        rejection_message = None
    elif total_points <= thresholds["review_max_points"]:
        verdict = "manual_review"
        main_message = loan_messages.get("manual_review", "Your application is under review.")
        rejection_message = None
    else:
        verdict = "rejected"
        prefix = loan_messages.get("rejected_prefix", "We are unable to approve your application.")
        suffix = loan_messages.get("rejected_suffix", "")
        main_message = prefix + " " + suffix
        rejection_message = main_message

    return {
        "verdict": verdict,
        "total_penalty_points": total_points,
        "rule_results": rule_results,
        "tier1_failure": None,
        "rejection_message": rejection_message,
        "approved_message": main_message if verdict == "approved" else None,
        "main_message": main_message,
        "failed_rules_summary": failed_reasons_readable,
        "gemini_verdict": None,  # V2 placeholder
    }
