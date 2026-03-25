"""
Question bank — every question the chatbot can ask, for both loan types.

Each QuestionDefinition is a plain dict with:
    id              – unique question ID (e.g. "PL-Q01")
    text            – the bot message shown in chat
    input_type      – one of: slider, number_currency, date_picker,
                      single_select, dropdown, yes_no
    unit_suffix     – optional label (e.g. "per month")
    options         – list[{value, label}] for select/dropdown, else None
    data_key        – key written into applicant_data (or into the namespace sub-dict)
    data_namespace  – None (flat PL dict), "student", or "co_applicant"
    batch           – 0-5; batch 0 = opening questions
    condition       – callable(applicant_data) -> bool, or None = always show
    loan_type       – "personal_loan" or "education_loan"
    branch          – None | "salaried" | "self_employed"
    feeds_rules     – list of rule IDs that consume this answer (informational)

Slider questions may carry extra keys: slider_min, slider_max, slider_step, slider_default.
"""


# ═════════════════════════════════════════════════════════════════════════════
# PERSONAL LOAN QUESTIONS  (PL-Q01 … PL-Q29)
# ═════════════════════════════════════════════════════════════════════════════

PERSONAL_LOAN_QUESTIONS = [

    # ── BATCH 0  Opening ─────────────────────────────────────────────────────

    {
        "id": "PL-Q01",
        "text": "How much would you like to borrow?",
        "input_type": "slider",
        "unit_suffix": None,
        "options": None,
        "data_key": "loan_amount",
        "data_namespace": None,
        "batch": 0,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T1-09", "PL-T1-10"],
        "slider_min": 50000,
        "slider_max": 4000000,
        "slider_step": 10000,
        "slider_default": 300000,
    },
    {
        "id": "PL-Q02",
        "text": "For how many months would you like the loan?",
        "input_type": "slider",
        "unit_suffix": "months",
        "options": None,
        "data_key": "tenure_months",
        "data_namespace": None,
        "batch": 0,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-10", "PL-T3-07"],
        "slider_min": 12,
        "slider_max": 60,
        "slider_step": 6,
        "slider_default": 36,
    },
    {
        "id": "PL-Q03",
        "text": "What is the purpose of this loan?",
        "input_type": "dropdown",
        "unit_suffix": None,
        "options": [
            {"value": "home_renovation", "label": "Home renovation"},
            {"value": "wedding", "label": "Wedding / social event"},
            {"value": "travel", "label": "Travel"},
            {"value": "medical", "label": "Medical expenses"},
            {"value": "education", "label": "Education"},
            {"value": "debt_consolidation", "label": "Debt consolidation"},
            {"value": "business", "label": "Business purposes"},
            {"value": "other", "label": "Other"},
        ],
        "data_key": "loan_purpose",
        "data_namespace": None,
        "batch": 0,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": [],
    },

    # ── BATCH 1  Personal details ────────────────────────────────────────────

    {
        "id": "PL-Q04",
        "text": "What is your date of birth?",
        "input_type": "date_picker",
        "unit_suffix": None,
        "options": None,
        "data_key": "dob",
        "data_namespace": None,
        "batch": 1,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T1-01", "PL-T3-07"],
    },
    {
        "id": "PL-Q05",
        "text": "What is your employment status?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "salaried", "label": "Salaried employee"},
            {"value": "self_employed", "label": "Self-employed / freelancer"},
            {"value": "business_owner", "label": "Business owner"},
        ],
        "data_key": "employment_type",
        "data_namespace": None,
        "batch": 1,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T1-02"],
    },
    {
        "id": "PL-Q06",
        "text": "Are you an Indian resident?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "is_indian_resident",
        "data_namespace": None,
        "batch": 1,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T1-08"],
    },
    {
        "id": "PL-Q07",
        "text": "What type of residence do you currently live in?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "owned", "label": "Owned (self / family)"},
            {"value": "rented", "label": "Rented"},
            {"value": "pg", "label": "PG / hostel"},
            {"value": "family", "label": "Staying with family"},
        ],
        "data_key": "residence_type",
        "data_namespace": None,
        "batch": 1,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T3-01", "PL-T3-06"],
    },
    {
        "id": "PL-Q30",
        "text": "How long have you lived at your current address?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_6m", "label": "Less than 6 months"},
            {"value": "6_12_months", "label": "6 \u2013 12 months"},
            {"value": "1_3_years", "label": "1 \u2013 3 years"},
            {"value": "3_plus_years", "label": "More than 3 years"},
        ],
        "data_key": "address_duration",
        "data_namespace": None,
        "batch": 1,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-16"],
    },
    {
        "id": "PL-Q08",
        "text": "How many financial dependants do you have? (spouse, children, parents you support)",
        "input_type": "dropdown",
        "unit_suffix": None,
        "options": [
            {"value": 0, "label": "None"},
            {"value": 1, "label": "1"},
            {"value": 2, "label": "2"},
            {"value": 3, "label": "3"},
            {"value": 4, "label": "4"},
            {"value": 5, "label": "5 or more"},
        ],
        "data_key": "dependants",
        "data_namespace": None,
        "batch": 1,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T3-01"],
    },

    # ── BATCH 2  Employment — Salaried branch ────────────────────────────────

    {
        "id": "PL-Q09",
        "text": "What is your net monthly take-home salary (after all deductions)?",
        "input_type": "number_currency",
        "unit_suffix": "per month",
        "options": None,
        "data_key": "net_monthly_salary",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "salaried",
        "feeds_rules": ["PL-T1-03", "PL-T3-01"],
    },
    {
        "id": "PL-Q10",
        "text": "How long have you been with your current employer?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_3m", "label": "Less than 3 months"},
            {"value": "3_6_months", "label": "3 \u2013 6 months"},
            {"value": "6_12_months", "label": "6 \u2013 12 months"},
            {"value": "1_2_years", "label": "1 \u2013 2 years"},
            {"value": "2_plus_years", "label": "More than 2 years"},
        ],
        "data_key": "current_employer_tenure",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "salaried",
        "feeds_rules": ["PL-T2-04", "PL-T3-05"],
    },
    {
        "id": "PL-Q11",
        "text": "What is your total work experience across all employers?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_1_year", "label": "Less than 1 year"},
            {"value": "1_2_years", "label": "1 \u2013 2 years"},
            {"value": "2_5_years", "label": "2 \u2013 5 years"},
            {"value": "5_plus_years", "label": "More than 5 years"},
        ],
        "data_key": "total_work_experience",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "salaried",
        "feeds_rules": ["PL-T2-05"],
    },
    {
        "id": "PL-Q12",
        "text": "Which best describes your employer?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "government", "label": "Government / defence"},
            {"value": "psu", "label": "Public Sector Undertaking (PSU)"},
            {"value": "large_private", "label": "Large private company (MNC / listed)"},
            {"value": "mid_size_private", "label": "Mid-size private company"},
            {"value": "small_startup", "label": "Small company / startup"},
        ],
        "data_key": "employer_category",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "salaried",
        "feeds_rules": ["PL-T2-14"],
    },
    {
        "id": "PL-Q13",
        "text": "How consistent has your salary been over the past 6 months?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "consistent", "label": "Consistent \u2014 same amount each month"},
            {"value": "minor_under_20", "label": "Minor variation \u2014 within 20%"},
            {"value": "major_over_20", "label": "Significant variation \u2014 more than 20%"},
        ],
        "data_key": "salary_consistency",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "salaried",
        "feeds_rules": ["PL-T2-07"],
    },

    # ── BATCH 2  Employment — Self-employed branch ───────────────────────────

    {
        "id": "PL-Q14",
        "text": "What is your average net monthly income from your business / freelance work?",
        "input_type": "number_currency",
        "unit_suffix": "per month",
        "options": None,
        "data_key": "monthly_net_income_se",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "self_employed",
        "feeds_rules": ["PL-T1-04"],
    },
    {
        "id": "PL-Q15",
        "text": "How long has your business / practice been operating?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_1_year", "label": "Less than 1 year"},
            {"value": "1_2_years", "label": "1 \u2013 2 years"},
            {"value": "2_3_years", "label": "2 \u2013 3 years"},
            {"value": "3_plus_years", "label": "More than 3 years"},
        ],
        "data_key": "business_vintage",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "self_employed",
        "feeds_rules": ["PL-T2-06", "PL-T3-02"],
    },
    {
        "id": "PL-Q16",
        "text": "Which best describes your business / professional setup?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "government", "label": "Government contractor / PSU supplier"},
            {"value": "large_private", "label": "Registered company with major clients"},
            {"value": "mid_size_private", "label": "Mid-size business"},
            {"value": "small_startup", "label": "Small business / startup"},
            {"value": "freelancer", "label": "Freelancer / consultant / sole proprietor"},
        ],
        "data_key": "business_category",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "self_employed",
        "feeds_rules": ["PL-T2-14"],
    },
    {
        "id": "PL-Q17",
        "text": "How consistent has your income been over the past 6 months?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "consistent", "label": "Consistent \u2014 similar each month"},
            {"value": "minor_under_20", "label": "Minor variation \u2014 within 20%"},
            {"value": "major_over_20", "label": "Significant variation \u2014 more than 20%"},
        ],
        "data_key": "income_consistency_se",
        "data_namespace": None,
        "batch": 2,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": "self_employed",
        "feeds_rules": ["PL-T2-07"],
    },
    {
        "id": "PL-CQ-03",
        "text": "How would you describe your primary source of business income?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "regular_retainer", "label": "Regular retainer or long-term contracts with established clients"},
            {"value": "recurring_clients", "label": "Project-based work with recurring clients"},
            {"value": "new_clients", "label": "Project-based work with new or varying clients"},
            {"value": "retail_service", "label": "Retail, trading, or service business with regular customers"},
            {"value": "seasonal", "label": "Seasonal business with predictable annual cycles"},
            {"value": "other_prefer_not", "label": "Other / Prefer not to say"},
        ],
        "data_key": "business_income_nature",
        "data_namespace": None,
        "batch": 2,
        "condition": lambda d: d.get("employment_type") in ("self_employed", "business_owner"),
        "loan_type": "personal_loan",
        "branch": "self_employed",
        "feeds_rules": [],
    },

    # ── BATCH 3  Existing obligations ────────────────────────────────────────

    {
        "id": "PL-Q23",
        "text": "Do you currently have any active loans (home loan, car loan, personal loan, etc.)?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "has_active_loans",
        "data_namespace": None,
        "batch": 3,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-11"],
    },
    {
        "id": "PL-Q24",
        "text": "How many active loans do you currently have?",
        "input_type": "dropdown",
        "unit_suffix": None,
        "options": [
            {"value": 1, "label": "1"},
            {"value": 2, "label": "2"},
            {"value": 3, "label": "3"},
            {"value": 4, "label": "4"},
            {"value": 5, "label": "5 or more"},
        ],
        "data_key": "active_loan_count",
        "data_namespace": None,
        "batch": 3,
        "condition": lambda d: d.get("has_active_loans") is True,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-11"],
    },
    {
        "id": "PL-Q25",
        "text": "What is the total monthly EMI you pay on all existing loans?",
        "input_type": "number_currency",
        "unit_suffix": "per month",
        "options": None,
        "data_key": "total_existing_emi",
        "data_namespace": None,
        "batch": 3,
        "condition": lambda d: d.get("has_active_loans") is True,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-01", "PL-T2-02"],
    },
    {
        "id": "PL-CQ-01",
        "text": "What types of loans make up your existing EMIs? Select all that apply.",
        "input_type": "multi_select",
        "unit_suffix": None,
        "options": [
            {"value": "home_loan", "label": "Home loan"},
            {"value": "car_loan", "label": "Car or vehicle loan"},
            {"value": "education_loan", "label": "Education loan"},
            {"value": "personal_loan", "label": "Personal loan"},
            {"value": "business_loan", "label": "Business loan"},
            {"value": "credit_card_emi", "label": "Credit card EMI conversion"},
            {"value": "other", "label": "Other"},
        ],
        "data_key": "existing_loan_types",
        "data_namespace": None,
        "batch": 3,
        "condition": lambda d: d.get("has_active_loans") is True,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-17"],
    },

    # ── BATCH 4  Credit profile (early check) ──────────────────────────────

    {
        "id": "PL-Q18",
        "text": "What is your CIBIL / credit score? (If unsure, you can check for free on the CIBIL website.)",
        "input_type": "slider",
        "unit_suffix": None,
        "options": None,
        "data_key": "cibil_score",
        "data_namespace": None,
        "batch": 4,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T1-05", "PL-T2-03", "PL-T3-03"],
        "slider_min": 300,
        "slider_max": 900,
        "slider_step": 1,
        "slider_default": 720,
    },
    {
        "id": "PL-CQ-02",
        "text": "Have you had any loan or credit card payment that was more than 30 days overdue in the last 2 years?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "no_overdue", "label": "No \u2014 all payments have been on time"},
            {"value": "once_over_12m", "label": "Yes \u2014 once, more than 12 months ago"},
            {"value": "once_within_12m", "label": "Yes \u2014 once, within the last 12 months"},
            {"value": "more_than_once", "label": "Yes \u2014 more than once"},
            {"value": "not_sure", "label": "I am not sure"},
        ],
        "data_key": "recent_overdue_history",
        "data_namespace": None,
        "batch": 4,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-18"],
    },
    {
        "id": "PL-Q19",
        "text": "Have you filed your Income Tax Return (ITR) for the last 2 financial years?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "itr_filed",
        "data_namespace": None,
        "batch": 4,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T1-ITR"],
    },
    {
        "id": "PL-Q20",
        "text": "Has any of your loans or credit accounts ever been marked as defaulted, written off, or settled at less than full value?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "has_npa_or_writeoff",
        "data_namespace": None,
        "batch": 4,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T1-06", "PL-T1-07"],
    },
    {
        "id": "PL-Q21",
        "text": "Do you own any property (house, flat, or plot) in your name?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "owns_other_property",
        "data_namespace": None,
        "batch": 4,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T3-06"],
    },
    {
        "id": "PL-Q22",
        "text": "How long have you had a credit history (credit cards, loans, etc.)?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_6m", "label": "Less than 6 months"},
            {"value": "6_12_months", "label": "6 \u2013 12 months"},
            {"value": "1_3_years", "label": "1 \u2013 3 years"},
            {"value": "3_plus_years", "label": "More than 3 years"},
        ],
        "data_key": "credit_history_length",
        "data_namespace": None,
        "batch": 4,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T3-04"],
    },

    # ── BATCH 5  Credit behaviour ────────────────────────────────────────────

    {
        "id": "PL-Q26",
        "text": "Have you had any EMI bounce (missed payment) in the last 6 months?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "no", "label": "No, all payments on time"},
            {"value": "once", "label": "Once"},
            {"value": "multiple", "label": "Multiple times"},
        ],
        "data_key": "emi_bounce_history",
        "data_namespace": None,
        "batch": 5,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-08"],
    },
    {
        "id": "PL-Q27",
        "text": "How many new loan or credit card applications have you made in the last 6 months?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "none", "label": "None"},
            {"value": "1_2_times", "label": "1 \u2013 2"},
            {"value": "3_4_times", "label": "3 \u2013 4"},
            {"value": "5_or_more", "label": "5 or more"},
        ],
        "data_key": "credit_enquiries_6m",
        "data_namespace": None,
        "batch": 5,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-12"],
    },
    {
        "id": "PL-Q28",
        "text": "Do you have any credit cards?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "has_credit_cards",
        "data_namespace": None,
        "batch": 5,
        "condition": None,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-13"],
    },
    {
        "id": "PL-Q29",
        "text": "Approximately what percentage of your total credit card limit have you used?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_30", "label": "Less than 30%"},
            {"value": "30_75", "label": "30 \u2013 75%"},
            {"value": "75_90", "label": "75 \u2013 90%"},
            {"value": "more_than_90", "label": "More than 90%"},
        ],
        "data_key": "credit_card_utilisation",
        "data_namespace": None,
        "batch": 5,
        "condition": lambda d: d.get("has_credit_cards") is True,
        "loan_type": "personal_loan",
        "branch": None,
        "feeds_rules": ["PL-T2-13"],
    },
]


# ═════════════════════════════════════════════════════════════════════════════
# EDUCATION LOAN QUESTIONS  (EL-Q01 … EL-Q23)
# ═════════════════════════════════════════════════════════════════════════════

EDUCATION_LOAN_QUESTIONS = [

    # ── BATCH 0  Opening ─────────────────────────────────────────────────────

    {
        "id": "EL-Q01",
        "text": "How much education loan are you looking for?",
        "input_type": "slider",
        "unit_suffix": None,
        "options": None,
        "data_key": "loan_amount",
        "data_namespace": None,
        "batch": 0,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-06", "EL-T1-07"],
        "slider_min": 50000,
        "slider_max": 20000000,
        "slider_step": 100000,
        "slider_default": 500000,
    },

    # ── BATCH 1  Student information ─────────────────────────────────────────

    {
        "id": "EL-Q02",
        "text": "What is the student's date of birth?",
        "input_type": "date_picker",
        "unit_suffix": None,
        "options": None,
        "data_key": "dob",
        "data_namespace": "student",
        "batch": 1,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-01"],
    },
    {
        "id": "EL-Q03",
        "text": "Does the student have a confirmed admission offer from the institution?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "has_admission_offer",
        "data_namespace": "student",
        "batch": 1,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-02"],
    },
    {
        "id": "EL-Q04",
        "text": "What type of institution is the student enrolling in?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "premier", "label": "Premier institution (IIT / NIT / IIM / AIIMS)"},
            {"value": "government", "label": "Government college / central university"},
            {"value": "top_private", "label": "Top-ranked private institution (NIRF top 50)"},
            {"value": "mid_tier_private", "label": "Mid-tier private institution"},
            {"value": "unrecognised", "label": "Unrecognised / not UGC or AICTE approved"},
        ],
        "data_key": "institution_category",
        "data_namespace": "student",
        "batch": 1,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-03", "EL-T2-05", "EL-T3-01", "EL-T3-04"],
    },
    {
        "id": "EL-Q09",
        "text": "Will the student be studying in India or abroad?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "india", "label": "India"},
            {"value": "abroad", "label": "Abroad"},
        ],
        "data_key": "study_destination",
        "data_namespace": "student",
        "batch": 1,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T3-03"],
    },

    # ── BATCH 2  Course details ──────────────────────────────────────────────

    {
        "id": "EL-Q05",
        "text": "What type of course is the student pursuing?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "engineering", "label": "Engineering / Technology"},
            {"value": "medicine", "label": "Medicine / Healthcare"},
            {"value": "mba", "label": "MBA / Management"},
            {"value": "law", "label": "Law"},
            {"value": "diploma", "label": "Diploma / Vocational training"},
            {"value": "other_professional", "label": "Other professional course"},
            {"value": "general_degree", "label": "Science / Arts / Commerce (general degree)"},
        ],
        "data_key": "course_type",
        "data_namespace": "student",
        "batch": 2,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-06"],
    },
    {
        "id": "EL-Q06",
        "text": "What was the student's score / percentage in their most recent qualifying exam?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "90_above", "label": "90% or above"},
            {"value": "75_90", "label": "75 \u2013 90%"},
            {"value": "60_75", "label": "60 \u2013 75%"},
            {"value": "50_60", "label": "50 \u2013 60%"},
            {"value": "below_50", "label": "Below 50%"},
        ],
        "data_key": "last_exam_score_bucket",
        "data_namespace": "student",
        "batch": 2,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-07", "EL-T3-04"],
    },
    {
        "id": "EL-Q07",
        "text": "What is the total duration of the course?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": 12, "label": "1 year"},
            {"value": 18, "label": "1.5 years"},
            {"value": 24, "label": "2 years"},
            {"value": 36, "label": "3 years"},
            {"value": 48, "label": "4 years"},
            {"value": 60, "label": "5 years"},
            {"value": 72, "label": "6 years"},
            {"value": 84, "label": "7 years"},
        ],
        "data_key": "course_duration_months",
        "data_namespace": "student",
        "batch": 2,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-11", "EL-T3-05"],
    },
    {
        "id": "EL-Q08",
        "text": "What is the total estimated course fee (tuition + all other fees)?",
        "input_type": "number_currency",
        "unit_suffix": "total",
        "options": None,
        "data_key": "total_course_fee",
        "data_namespace": "student",
        "batch": 2,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-09"],
    },
    {
        "id": "EL-CQ-01",
        "text": "Does the student have any of the following? Select all that apply.",
        "input_type": "multi_select",
        "unit_suffix": None,
        "options": [
            {"value": "placement_guarantee", "label": "Confirmed job offer or placement guarantee from the institution"},
            {"value": "scholarship_25pct", "label": "Scholarship covering at least 25% of the total course fee"},
            {"value": "prior_work_experience", "label": "Relevant prior work experience or internships in this field"},
            {"value": "family_business", "label": "A family business the student will return to after graduation"},
            {"value": "none_of_above", "label": "None of the above"},
        ],
        "data_key": "student_employment_context",
        "data_namespace": "student",
        "batch": 2,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-16"],
    },

    # ── BATCH 3  Co-applicant details ────────────────────────────────────────

    {
        "id": "EL-Q10",
        "text": "What is the co-applicant's relationship to the student?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "father", "label": "Father"},
            {"value": "mother", "label": "Mother"},
            {"value": "spouse", "label": "Spouse"},
            {"value": "legal_guardian", "label": "Legal guardian"},
            {"value": "other", "label": "Other family member"},
        ],
        "data_key": "relationship",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-04"],
    },
    {
        "id": "EL-Q11",
        "text": "What is the co-applicant's date of birth?",
        "input_type": "date_picker",
        "unit_suffix": None,
        "options": None,
        "data_key": "dob",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T3-05"],
    },
    {
        "id": "EL-Q12b",
        "text": "What is the co-applicant's employment status?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "salaried", "label": "Salaried employee"},
            {"value": "self_employed", "label": "Self-employed / business owner"},
            {"value": "retired", "label": "Retired"},
            {"value": "homemaker", "label": "Homemaker"},
        ],
        "data_key": "employment_type",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": [],
    },
    {
        "id": "EL-Q12",
        "text": "What is the co-applicant's net monthly income (take-home)?",
        "input_type": "number_currency",
        "unit_suffix": "per month",
        "options": None,
        "data_key": "net_monthly_income",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-05", "EL-T3-02", "EL-T3-07"],
    },
    {
        "id": "EL-Q13",
        "text": "How long has the co-applicant been in their current job or profession?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_1_year", "label": "Less than 1 year"},
            {"value": "1_2_years", "label": "1 \u2013 2 years"},
            {"value": "2_5_years", "label": "2 \u2013 5 years"},
            {"value": "5_plus_years", "label": "More than 5 years"},
            {"value": "retired_na", "label": "Retired / not applicable"},
        ],
        "data_key": "employment_tenure",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-04"],
    },
    {
        "id": "EL-Q14",
        "text": "Has the co-applicant filed their Income Tax Return (ITR) for the last 2 financial years?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "itr_filed",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-10"],
    },
    {
        "id": "EL-Q24",
        "text": "How long has the co-applicant lived at their current address?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "less_than_6m", "label": "Less than 6 months"},
            {"value": "6_12_months", "label": "6 \u2013 12 months"},
            {"value": "1_3_years", "label": "1 \u2013 3 years"},
            {"value": "3_plus_years", "label": "More than 3 years"},
        ],
        "data_key": "address_duration",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-15"],
    },
    {
        "id": "EL-Q15",
        "text": "Does the co-applicant currently have any active loans (home, car, personal, etc.)?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "has_active_loans",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-12"],
    },
    {
        "id": "EL-Q16",
        "text": "How many active loans does the co-applicant currently have?",
        "input_type": "dropdown",
        "unit_suffix": None,
        "options": [
            {"value": 1, "label": "1"},
            {"value": 2, "label": "2"},
            {"value": 3, "label": "3"},
            {"value": 4, "label": "4"},
            {"value": 5, "label": "5 or more"},
        ],
        "data_key": "active_loan_count",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": lambda d: d.get("co_applicant", {}).get("has_active_loans") is True,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-12"],
    },
    {
        "id": "EL-Q17",
        "text": "What is the total monthly EMI the co-applicant pays on all existing loans?",
        "input_type": "number_currency",
        "unit_suffix": "per month",
        "options": None,
        "data_key": "total_existing_emi",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": lambda d: d.get("co_applicant", {}).get("has_active_loans") is True,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-01", "EL-T2-02"],
    },
    {
        "id": "EL-Q18",
        "text": "How many financial dependants does the co-applicant support (including the student)?",
        "input_type": "dropdown",
        "unit_suffix": None,
        "options": [
            {"value": 0, "label": "None besides the student"},
            {"value": 1, "label": "1"},
            {"value": 2, "label": "2"},
            {"value": 3, "label": "3"},
            {"value": 4, "label": "4"},
            {"value": 5, "label": "5 or more"},
        ],
        "data_key": "dependants",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T3-07"],
    },
    {
        "id": "EL-CQ-02",
        "text": "Does the co-applicant have any of the following additional income sources or financial assets? Select all that apply.",
        "input_type": "multi_select",
        "unit_suffix": None,
        "options": [
            {"value": "rental_income", "label": "Regular rental income from property"},
            {"value": "pension", "label": "Pension or provident fund payouts"},
            {"value": "fixed_deposits", "label": "Fixed deposits or savings sufficient to cover loan EMIs"},
            {"value": "investments", "label": "Investments such as mutual funds or shares"},
            {"value": "family_support", "label": "Financial support from other earning family members"},
            {"value": "none_of_above", "label": "None of the above"},
            {"value": "prefer_not_say", "label": "Prefer not to say"},
        ],
        "data_key": "coapplicant_additional_assets",
        "data_namespace": "co_applicant",
        "batch": 3,
        "condition": lambda d: d.get("co_applicant", {}).get("employment_type") == "retired" or (d.get("co_applicant", {}).get("net_monthly_income") or 999999) < 35000,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": [],
    },
    {
        "id": "EL-CQ-03",
        "text": "Apart from this loan, how is the remaining course fee being funded? Select all that apply.",
        "input_type": "multi_select",
        "unit_suffix": None,
        "options": [
            {"value": "scholarship_grant", "label": "Scholarship or grant covering part of the fees"},
            {"value": "personal_savings", "label": "Personal or family savings set aside for this purpose"},
            {"value": "family_support", "label": "Financial support from other family members"},
            {"value": "loan_covers_full", "label": "The loan covers the full fee amount \u2014 no other funding"},
            {"value": "prefer_not_say", "label": "Prefer not to say"},
        ],
        "data_key": "fee_funding_sources",
        "data_namespace": None,
        "batch": 3,
        "condition": lambda d: d.get("loan_amount", 0) > 1000000,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": [],
    },

    # ── BATCH 4  Collateral (controller skips this batch entirely when
    #    loan_amount <= config["product_limits"]["collateral_required_above"]) ─

    {
        "id": "EL-Q19",
        "text": "Are you able to offer collateral (property, fixed deposits, etc.) against this loan?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "collateral_offered",
        "data_namespace": "co_applicant",
        "batch": 4,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-08", "EL-T3-01", "EL-T3-03", "EL-T3-06"],
    },
    {
        "id": "EL-Q20",
        "text": "What type of collateral are you offering?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "property", "label": "Residential / commercial property"},
            {"value": "fixed_deposit", "label": "Fixed deposit / savings"},
            {"value": "other", "label": "Other asset"},
        ],
        "data_key": "collateral_type",
        "data_namespace": "co_applicant",
        "batch": 4,
        "condition": lambda d: d.get("co_applicant", {}).get("collateral_offered") is True,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": [],
    },

    # ── BATCH 5  Co-applicant credit profile ─────────────────────────────────

    {
        "id": "EL-Q21",
        "text": "What is the co-applicant's CIBIL / credit score?",
        "input_type": "slider",
        "unit_suffix": None,
        "options": None,
        "data_key": "cibil_score",
        "data_namespace": "co_applicant",
        "batch": 5,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-08", "EL-T2-03"],
        "slider_min": 300,
        "slider_max": 900,
        "slider_step": 1,
        "slider_default": 720,
    },
    {
        "id": "EL-Q22",
        "text": "Has any of the co-applicant's credit accounts been marked as defaulted, written off, or settled at less than full value?",
        "input_type": "yes_no",
        "unit_suffix": None,
        "options": None,
        "data_key": "has_npa_or_writeoff",
        "data_namespace": "co_applicant",
        "batch": 5,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T1-09", "EL-T1-10"],
    },
    {
        "id": "EL-Q23",
        "text": "Has the co-applicant missed any EMI payment in the last 6 months?",
        "input_type": "single_select",
        "unit_suffix": None,
        "options": [
            {"value": "no", "label": "No, all payments on time"},
            {"value": "once", "label": "Once"},
            {"value": "multiple", "label": "Multiple times"},
        ],
        "data_key": "emi_bounce_history",
        "data_namespace": "co_applicant",
        "batch": 5,
        "condition": None,
        "loan_type": "education_loan",
        "branch": None,
        "feeds_rules": ["EL-T2-13"],
    },
]


# ═════════════════════════════════════════════════════════════════════════════
# LOOKUP HELPERS
# ═════════════════════════════════════════════════════════════════════════════

ALL_QUESTIONS = PERSONAL_LOAN_QUESTIONS + EDUCATION_LOAN_QUESTIONS

# Fast lookup by ID
_QUESTION_BY_ID: dict[str, dict] = {q["id"]: q for q in ALL_QUESTIONS}


def get_question(question_id: str) -> dict | None:
    """Return a single QuestionDefinition by its ID, or None."""
    return _QUESTION_BY_ID.get(question_id)


def get_questions_for_loan_type(loan_type: str) -> list[dict]:
    """Return all questions for a given loan type, ordered by batch then list position."""
    return [q for q in ALL_QUESTIONS if q["loan_type"] == loan_type]


def get_questions_for_batch(loan_type: str, batch: int) -> list[dict]:
    """Return questions for a specific loan type and batch number."""
    return [
        q for q in ALL_QUESTIONS
        if q["loan_type"] == loan_type and q["batch"] == batch
    ]


def get_active_questions_for_batch(
    loan_type: str,
    batch: int,
    applicant_data: dict,
) -> list[dict]:
    """
    Return the questions that should actually be shown for a batch,
    after filtering by branch and condition.

    Branch logic:
        branch=None          -> always included
        branch="salaried"    -> included only if employment_type == "salaried"
        branch="self_employed" -> included if employment_type in ("self_employed", "business_owner")

    Condition logic:
        condition=None        -> always included
        condition=callable    -> included if callable(applicant_data) is truthy
    """
    raw = get_questions_for_batch(loan_type, batch)
    active = []
    for q in raw:
        # Branch filter
        branch = q.get("branch")
        if branch == "salaried":
            if applicant_data.get("employment_type") != "salaried":
                continue
        elif branch == "self_employed":
            if applicant_data.get("employment_type") not in ("self_employed", "business_owner"):
                continue

        # Condition filter
        cond = q.get("condition")
        if cond is not None and not cond(applicant_data):
            continue

        active.append(q)
    return active


# ── Batch metadata ───────────────────────────────────────────────────────────

BATCH_LABELS = {
    "personal_loan": {
        1: "Personal details",
        2: "Employment & income",
        3: "Existing obligations",
        4: "Credit profile",
        5: "Credit behaviour",
    },
    "education_loan": {
        1: "Student information",
        2: "Course details",
        3: "Co-applicant details",
        4: "Collateral information",
        5: "Credit profile",
    },
}

BATCH_COUNT = {
    "personal_loan": 5,
    "education_loan": 5,
}


def get_batch_label(loan_type: str, batch: int) -> str | None:
    """Return a human-friendly label for the progress bar, or None for unlabelled batches."""
    return BATCH_LABELS.get(loan_type, {}).get(batch)
