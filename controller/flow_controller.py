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
        "PL-T1-03", "PL-T1-04", "PL-T1-05", "PL-T1-06", "PL-T1-07",
        "PL-T1-ITR",
        "PL-T2-04", "PL-T2-05", "PL-T2-06", "PL-T2-07", "PL-T2-14",
        "PL-T3-05",
    ],
    3: ["PL-T2-11"],
    4: [],
    5: [
        "PL-T2-01", "PL-T2-02", "PL-T2-03", "PL-T2-08", "PL-T2-09",
        "PL-T2-10", "PL-T2-12", "PL-T2-13",
        "PL-T3-01", "PL-T3-02", "PL-T3-03", "PL-T3-04", "PL-T3-06",
        "PL-T3-07",
        "PL-T2-15",
    ],
}

EL_BATCH_RULES: dict[int, list[str]] = {
    0: ["EL-T1-06", "EL-T1-07"],
    1: ["EL-T1-01", "EL-T1-02", "EL-T1-03"],
    2: ["EL-T2-05", "EL-T2-06", "EL-T2-07", "EL-T2-09", "EL-T2-11"],
    3: ["EL-T1-04", "EL-T1-05", "EL-T2-04", "EL-T2-10", "EL-T2-15", "EL-T3-05", "EL-T3-07"],
    4: ["EL-T2-08", "EL-T3-01", "EL-T3-02", "EL-T3-03", "EL-T3-06"],
    5: [
        "EL-T1-08", "EL-T1-09", "EL-T1-10",
        "EL-T2-01", "EL-T2-02", "EL-T2-03", "EL-T2-12", "EL-T2-13",
        "EL-T2-14",
        "EL-T3-04",
    ],
}


def _get_batch_rules(loan_type: str) -> dict[int, list[str]]:
    return PL_BATCH_RULES if loan_type == "personal_loan" else EL_BATCH_RULES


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
        # After batch 3 we have income (batch 2) + existing EMIs (batch 3)
        # → compute FOIR
        income = _pl_income(data)
        existing_emi = data.get("total_existing_emi", 0)
        if data.get("has_active_loans") is False:
            data["total_existing_emi"] = 0
            existing_emi = 0
        if income > 0:
            data["_foir"] = compute_foir(existing_emi, income)

        # Loan-to-income ratio
        loan_amount = data.get("loan_amount", 0)
        if income > 0:
            data["_loan_to_income_ratio"] = compute_loan_to_income_ratio(
                loan_amount, income
            )

    if batch == 5:
        # Proposed EMI + total obligations (needs _foir from batch 3)
        loan_amount = data.get("loan_amount", 0)
        tenure = data.get("tenure_months", 0)
        rate = config["product_limits"]["assumed_interest_rate_pa"]
        proposed_emi = compute_proposed_emi(loan_amount, tenure, rate)
        data["_proposed_emi"] = proposed_emi

        income = _pl_income(data)
        existing_emi = data.get("total_existing_emi", 0)
        if income > 0:
            data["_total_obligations_ratio"] = compute_total_obligations_ratio(
                existing_emi, proposed_emi, income
            )


def _derive_el(batch: int, data: dict, config: dict):
    """EL derived calculation triggers."""
    co = data.setdefault("co_applicant", {})
    student = data.setdefault("student", {})

    if batch == 2:
        # Loan-to-course-fee ratio
        loan_amount = data.get("loan_amount", 0)
        total_fee = student.get("total_course_fee", 0)
        if total_fee > 0:
            data["_loan_to_course_fee_ratio"] = compute_loan_to_course_fee_ratio(
                loan_amount, total_fee
            )

    if batch == 3:
        # Co-applicant FOIR (if they have active loans)
        co_income = co.get("net_monthly_income", 0)
        co_emi = co.get("total_existing_emi", 0)
        if co.get("has_active_loans") is False:
            co["total_existing_emi"] = 0
            co_emi = 0
        if co_income > 0:
            co["_foir"] = compute_coapplicant_foir(co_emi, co_income)

        # Grace period for downstream calcs
        grace = config.get("moratorium", {}).get("grace_period_months", 12)
        data["_grace_period_months"] = grace

    if batch == 5:
        # Effective tenure + proposed EMI post moratorium + total obligations
        course_months = student.get("course_duration_months", 0)
        grace = data.get("_grace_period_months", 12)
        effective = compute_effective_tenure_el(course_months, grace)
        data["_effective_tenure_months"] = effective

        loan_amount = data.get("loan_amount", 0)
        rate = config["product_limits"]["assumed_interest_rate_pa"]
        proposed_emi = compute_proposed_emi_el(loan_amount, effective, rate)
        data["_proposed_emi_el"] = proposed_emi

        co_income = co.get("net_monthly_income", 0)
        co_emi = co.get("total_existing_emi", 0)
        if co_income > 0:
            co["_total_obligations_ratio"] = compute_el_total_obligations_ratio(
                co_emi, proposed_emi, co_income
            )


def _pl_income(data: dict) -> float:
    """Return the applicant's monthly income regardless of employment type."""
    if data.get("employment_type") == "salaried":
        return data.get("net_monthly_salary", 0)
    return data.get("monthly_net_income_se", 0)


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

def check_mid_batch(loan_type: str, question_id: str, applicant_data: dict) -> dict | None:
    """
    After certain questions are answered, check rules that can fire mid-batch.
    Returns a FlowEvent if the conversation should be interrupted, else None.

    Handles:
        EL-Q04 (institution_category)  → fires EL-T1-03 on "unrecognised"
        PL-Q19 (itr_filed)            → fires PL-T1-ITR on False
        PL-Q20 (has_npa_or_writeoff)  → fires PL-T1-06 / PL-T1-07 on True
        EL-Q22 (co-applicant NPA)     → fires EL-T1-09 / EL-T1-10 on True
    """
    config = get_config(loan_type)
    msgs = MESSAGES
    lt_key = "personal_loan" if loan_type == "personal_loan" else "education_loan"
    msg_pool = msgs.get(lt_key, {}).get("tier1_rejections", {})

    # EL: Unrecognised institution → immediate fail
    if question_id == "EL-Q04":
        results = evaluate_rules(applicant_data, config, ["EL-T1-03"])
        failure = get_tier1_failure(results)
        if failure:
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
        return _evt("batch_complete", batch=batch)

    results = evaluate_rules(applicant_data, config, rule_ids)
    all_rule_results.extend(results)

    # --- Tier 1 knockout ---
    t1_fail = get_tier1_failure(results)
    if t1_fail:
        rule_id = t1_fail["rule_id"]
        lt_key = "personal_loan" if loan_type == "personal_loan" else "education_loan"
        msg_pool = MESSAGES.get(lt_key, {}).get("tier1_rejections", {})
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
        return _evt(
            "hard_rejection",
            rule_id=rule_id,
            message=msg_pool.get(rule_id, hard.get("message", "")),
            rule_result=hard,
        )

    # --- Tenure suggestion (PL-T3-07) ---
    suggestion = get_suggestion(results)
    if suggestion:
        return _evt(
            "tenure_suggestion",
            rule_id=suggestion["rule_id"],
            message=suggestion.get("message", ""),
            suggested_tenure=config.get("tier3_rules", {}).get("age_tenure_max_months", 36),
            current_tenure=applicant_data.get("tenure_months"),
            rule_result=suggestion,
        )

    return _evt("batch_complete", batch=batch)


# ─────────────────────────────────────────────────────────────────────────────
# Final verdict
# ─────────────────────────────────────────────────────────────────────────────

def compute_verdict(loan_type: str, all_rule_results: list) -> dict:
    """
    After the last batch (batch 5), aggregate all rule results into a final verdict.
    Returns a FlowEvent of type "verdict".
    """
    config = get_config(loan_type)
    verdict_obj = compute_final_verdict(all_rule_results, config, MESSAGES, loan_type)
    return _evt("verdict", verdict=verdict_obj)


# ─────────────────────────────────────────────────────────────────────────────
# Batch progression
# ─────────────────────────────────────────────────────────────────────────────

def should_skip_batch(loan_type: str, batch: int, applicant_data: dict) -> bool:
    """
    Decide whether a batch should be skipped entirely.

    Skip conditions:
        PL batch 4  — always skipped (no collateral for personal loans)
        EL batch 4  — skipped if loan_amount <= collateral_required_above
    """
    if loan_type == "personal_loan" and batch == 4:
        return True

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
        # Still need to evaluate rules for skipped batches that have them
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

    # 2. Mid-batch check
    mid = check_mid_batch(loan_type, question["id"], applicant_data)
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
        return compute_verdict(loan_type, all_rule_results)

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
            return compute_verdict(loan_type, all_rule_results)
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
