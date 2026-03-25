"""
V1 vs V2 Session Comparison Dashboard.

Reads from the SQLite database to display all completed sessions with both
V1 rule-based and V2 Gemini verdicts. Shows agreement rates, trend charts,
and per-session detail views.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="InCred — Session Dashboard", layout="wide")

_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "sessions.db"


# ─────────────────────────────────────────────────────────────────────────────
# Database helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_conn():
    return sqlite3.connect(str(_DB_PATH), timeout=10)


def _load_sessions(filters: dict) -> list[dict]:
    """Load sessions with optional filters."""
    con = _get_conn()
    con.row_factory = sqlite3.Row
    query = (
        "SELECT * FROM sessions "
        "WHERE final_verdict IS NOT NULL AND final_verdict != 'abandoned' "
    )
    params = []

    if filters.get("loan_type") and filters["loan_type"] != "All":
        lt = "personal_loan" if filters["loan_type"] == "PL" else "education_loan"
        query += " AND loan_type = ?"
        params.append(lt)

    if filters.get("verdict") and filters["verdict"] != "All":
        query += " AND final_verdict = ?"
        params.append(filters["verdict"].lower().replace(" ", "_"))

    if filters.get("agreement") and filters["agreement"] != "All":
        if filters["agreement"] == "Agree":
            query += " AND gemini_verdict IS NOT NULL"
        elif filters["agreement"] == "Disagree":
            query += " AND gemini_verdict IS NOT NULL"

    query += " ORDER BY started_at DESC"
    rows = con.execute(query, params).fetchall()
    con.close()
    return [dict(r) for r in rows]


def _load_session_detail(session_id: str) -> dict:
    """Load full session data for detail view."""
    con = _get_conn()
    con.row_factory = sqlite3.Row

    session = dict(con.execute(
        "SELECT * FROM sessions WHERE session_id=?", (session_id,)
    ).fetchone())

    answers = [dict(r) for r in con.execute(
        "SELECT * FROM question_answers WHERE session_id=? ORDER BY id",
        (session_id,)
    ).fetchall()]

    derivations = [dict(r) for r in con.execute(
        "SELECT * FROM derived_calculations WHERE session_id=? ORDER BY id",
        (session_id,)
    ).fetchall()]

    rules = [dict(r) for r in con.execute(
        "SELECT * FROM rule_evaluations WHERE session_id=? ORDER BY id",
        (session_id,)
    ).fetchall()]

    con.close()
    return {
        "session": session,
        "answers": answers,
        "derivations": derivations,
        "rules": rules,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Recommended action logic
# ─────────────────────────────────────────────────────────────────────────────

def _get_recommended_action(v1: str, v2: str | None, confidence: str | None) -> str:
    """Confidence-calibrated override recommendation."""
    if not v2:
        return "V1 only — no V2 assessment"
    conf = (confidence or "medium").lower()
    key = (v1, v2, conf)

    ACTIONS = {
        ("approved", "approved", "high"): "Proceed — strong agreement",
        ("approved", "approved", "medium"): "Proceed — agreement",
        ("approved", "approved", "low"): "Soft review — low confidence",
        ("approved", "manual_review", "high"): "Flag for review — Gemini concern",
        ("approved", "manual_review", "medium"): "Proceed with note",
        ("approved", "manual_review", "low"): "Proceed with note",
        ("approved", "rejected", "high"): "Escalate — major disagreement",
        ("approved", "rejected", "medium"): "Flag for review",
        ("approved", "rejected", "low"): "Proceed with note",
        ("manual_review", "approved", "high"): "Consider approving — Gemini overrides",
        ("manual_review", "approved", "medium"): "Officer review recommended",
        ("manual_review", "approved", "low"): "Officer review recommended",
        ("manual_review", "manual_review", "high"): "Confirm manual review",
        ("manual_review", "manual_review", "medium"): "Confirm manual review",
        ("manual_review", "manual_review", "low"): "Confirm manual review",
        ("manual_review", "rejected", "high"): "Escalate — possible rejection",
        ("manual_review", "rejected", "medium"): "Officer review recommended",
        ("manual_review", "rejected", "low"): "Confirm manual review",
        ("rejected", "approved", "high"): "Escalate — major disagreement",
        ("rejected", "approved", "medium"): "Escalate — review needed",
        ("rejected", "approved", "low"): "Confirm rejection with officer",
        ("rejected", "manual_review", "high"): "Confirm rejection with officer",
        ("rejected", "manual_review", "medium"): "Confirm rejection with officer",
        ("rejected", "manual_review", "low"): "Confirm rejection",
        ("rejected", "rejected", "high"): "Confirmed rejection",
        ("rejected", "rejected", "medium"): "Confirmed rejection",
        ("rejected", "rejected", "low"): "Confirmed rejection",
    }
    return ACTIONS.get(key, "Review recommended")


def _parse_gemini(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Page layout
# ─────────────────────────────────────────────────────────────────────────────

st.title("Session Comparison Dashboard")
st.caption("V1 Rule-based vs V2 Gemini-assisted verdicts")

if not _DB_PATH.exists():
    st.warning("No session database found. Run the chatbot first to generate data.")
    st.stop()

# ── Filters ──────────────────────────────────────────────────────────────────

fcol1, fcol2, fcol3 = st.columns(3)
with fcol1:
    f_loan = st.selectbox("Loan type", ["All", "PL", "EL"])
with fcol2:
    f_verdict = st.selectbox("V1 Verdict", ["All", "Approved", "Manual_review", "Rejected"])
with fcol3:
    f_agree = st.selectbox("Agreement", ["All", "Agree", "Disagree"])

filters = {"loan_type": f_loan, "verdict": f_verdict, "agreement": f_agree}
sessions = _load_sessions(filters)

# Separate V2 sessions and filter by agreement if needed
v2_sessions = []
for s in sessions:
    gv = _parse_gemini(s.get("gemini_verdict"))
    s["_gv"] = gv
    if gv and gv.get("verdict"):
        s["_has_v2"] = True
        s["_agrees"] = s["final_verdict"] == gv["verdict"]
    else:
        s["_has_v2"] = False
        s["_agrees"] = None

if f_agree == "Agree":
    sessions = [s for s in sessions if s.get("_agrees") is True]
elif f_agree == "Disagree":
    sessions = [s for s in sessions if s.get("_agrees") is False]

# ── Summary metrics ──────────────────────────────────────────────────────────

total = len(sessions)
v2_count = sum(1 for s in sessions if s.get("_has_v2"))
agree_count = sum(1 for s in sessions if s.get("_agrees") is True)
disagree_count = sum(1 for s in sessions if s.get("_agrees") is False)
agreement_rate = (agree_count / v2_count * 100) if v2_count > 0 else 0

# Most common disagreement pattern
disagree_patterns = {}
for s in sessions:
    if s.get("_agrees") is False and s.get("_gv"):
        pattern = f"V1: {s['final_verdict']} → V2: {s['_gv']['verdict']}"
        disagree_patterns[pattern] = disagree_patterns.get(pattern, 0) + 1
top_pattern = max(disagree_patterns, key=disagree_patterns.get) if disagree_patterns else "N/A"

# Avg penalty for approved
approved_pts = [s["total_penalty_points"] for s in sessions
                if s["final_verdict"] == "approved" and s["total_penalty_points"] is not None]
avg_pts = sum(approved_pts) / len(approved_pts) if approved_pts else 0

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Sessions", total)
m2.metric("V1/V2 Agreement", f"{agreement_rate:.0f}%" if v2_count else "N/A")
m3.metric("Top Disagreement", top_pattern)
m4.metric("Avg Pts (Approved)", f"{avg_pts:.1f}")

# ── Trend charts ─────────────────────────────────────────────────────────────

if v2_count >= 2:
    st.markdown("---")
    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.subheader("Agreement Rate Over Time")
        # Group by date
        from collections import defaultdict
        daily = defaultdict(lambda: {"agree": 0, "total": 0})
        for s in sessions:
            if s.get("_has_v2"):
                date_str = s["started_at"][:10]
                daily[date_str]["total"] += 1
                if s.get("_agrees"):
                    daily[date_str]["agree"] += 1
        if daily:
            import pandas as pd
            df = pd.DataFrame([
                {"Date": d, "Agreement %": (v["agree"] / v["total"] * 100) if v["total"] else 0}
                for d, v in sorted(daily.items())
            ])
            st.line_chart(df.set_index("Date"))

    with chart_col2:
        st.subheader("Rules Causing Disagreements")
        # Find which rules have penalty points in disagreeing sessions
        disagree_sids = [s["session_id"] for s in sessions if s.get("_agrees") is False]
        if disagree_sids:
            con = _get_conn()
            placeholders = ",".join("?" * len(disagree_sids))
            rows = con.execute(
                f"SELECT rule_id, COUNT(*) as cnt FROM rule_evaluations "
                f"WHERE session_id IN ({placeholders}) AND penalty_points > 0 "
                f"GROUP BY rule_id ORDER BY cnt DESC LIMIT 10",
                disagree_sids,
            ).fetchall()
            con.close()
            if rows:
                import pandas as pd
                df = pd.DataFrame(rows, columns=["Rule", "Frequency"])
                st.dataframe(
                    df,
                    column_config={
                        "Frequency": st.column_config.ProgressColumn(
                            min_value=0, max_value=max(r[1] for r in rows),
                            format="%d",
                        )
                    },
                    hide_index=True,
                    use_container_width=True,
                )
            else:
                st.caption("No penalty-bearing rules in disagreeing sessions")
        else:
            st.caption("No disagreements found")

# ── Session table ────────────────────────────────────────────────────────────

st.markdown("---")
st.subheader("Sessions")

if not sessions:
    st.info("No sessions match the current filters.")
    st.stop()

for s in sessions:
    gv = s.get("_gv")
    sid_short = s["session_id"][:8]
    loan_label = "PL" if s["loan_type"] == "personal_loan" else "EL"
    v1_verdict = (s["final_verdict"] or "N/A").upper().replace("_", " ")
    v1_pts = s.get("total_penalty_points", "—")
    date_str = s["started_at"][:16].replace("T", " ")

    if gv and gv.get("verdict"):
        v2_verdict = gv["verdict"].upper().replace("_", " ")
        v2_conf = (gv.get("confidence") or "—").capitalize()
        agrees = s.get("_agrees", None)
        agree_icon = "&#9989;" if agrees else "&#9888;&#65039;"
        action = _get_recommended_action(s["final_verdict"], gv["verdict"], gv.get("confidence"))
        key_factor = gv.get("disagreement_explanation", "—") if not agrees else "—"
    else:
        v2_verdict = "N/A"
        v2_conf = "—"
        agree_icon = "—"
        action = "V1 only"
        key_factor = "—"

    with st.expander(f"{agree_icon} **{sid_short}** | {loan_label} | {date_str} | V1: {v1_verdict} ({v1_pts} pts) | V2: {v2_verdict} ({v2_conf}) | {action}"):
        detail = _load_session_detail(s["session_id"])

        # Section 1: Applicant snapshot
        st.markdown("#### Applicant Snapshot")
        snap_cols = st.columns(3)
        answers_by_id = {a["question_id"]: a for a in detail["answers"]}
        key_fields_left = [
            ("Loan amount", "PL-Q01" if loan_label == "PL" else "EL-Q01"),
            ("CIBIL score", "PL-Q18" if loan_label == "PL" else "EL-Q21"),
        ]
        key_fields_mid = [
            ("Employment type", "PL-Q05" if loan_label == "PL" else "EL-Q12b"),
            ("Income", "PL-Q09" if loan_label == "PL" else "EL-Q12"),
        ]
        for col, fields in zip(snap_cols[:2], [key_fields_left, key_fields_mid]):
            with col:
                for label, qid in fields:
                    a = answers_by_id.get(qid)
                    val = a["answer_display"] if a else "N/A"
                    st.markdown(f"**{label}:** {val}")
        with snap_cols[2]:
            st.markdown(f"**V1 Penalty Points:** {v1_pts}")
            if gv and gv.get("confidence"):
                st.markdown(f"**V2 Confidence:** {gv['confidence'].capitalize()}")

        # Section 2: Derivations
        if detail["derivations"]:
            st.markdown("#### Derived Calculations")
            deriv_data = []
            for d in detail["derivations"]:
                inputs = json.loads(d["inputs"]) if d["inputs"] else {}
                inputs_str = ", ".join(f"{k}={v}" for k, v in inputs.items())
                deriv_data.append({
                    "Calculation": d["calc_name"],
                    "Inputs": inputs_str,
                    "Result": f"{d['result']:.4f}" if d["result"] is not None else "N/A",
                })
            st.dataframe(deriv_data, hide_index=True, use_container_width=True)

        # Section 3: V1 rules breakdown
        if detail["rules"]:
            st.markdown("#### V1 Rules Evaluation")
            rule_data = []
            for r in detail["rules"]:
                outcome_icon = {"pass": "Pass", "borderline": "Borderline",
                                "fail": "Fail", "hard_reject": "Hard Reject",
                                "skipped": "Skipped"}.get(r["outcome"], r["outcome"])
                rule_data.append({
                    "Rule": r["rule_id"],
                    "Description": r["rule_name"],
                    "Outcome": outcome_icon,
                    "Points": f"+{r['penalty_points']}" if r["penalty_points"] > 0 else "0",
                })
            st.dataframe(rule_data, hide_index=True, use_container_width=True)

        # Section 4: V2 Gemini assessment
        if gv and gv.get("verdict"):
            st.markdown("#### V2 Gemini Assessment")
            gcol1, gcol2 = st.columns(2)
            with gcol1:
                st.markdown(f"**Verdict:** {gv['verdict'].upper().replace('_', ' ')}")
                st.markdown(f"**Confidence:** {gv.get('confidence', 'N/A').capitalize()}")
                st.markdown(f"**Reasoning:** {gv.get('reasoning', 'N/A')}")
            with gcol2:
                strengths = gv.get("key_strengths", [])
                if strengths:
                    st.markdown("**Key Strengths:**")
                    for s_item in strengths:
                        st.markdown(f"- :green[{s_item}]")
                concerns = gv.get("key_concerns", [])
                if concerns:
                    st.markdown("**Key Concerns:**")
                    for c_item in concerns:
                        st.markdown(f"- :orange[{c_item}]")

            if not gv.get("agreement_with_rules_engine", True):
                st.warning(f"**Disagreement:** {gv.get('disagreement_explanation', 'N/A')}")
                missed = gv.get("factors_rules_engine_missed", [])
                if missed:
                    st.markdown("**Factors V1 missed:** " + ", ".join(missed))
                overcounted = gv.get("factors_rules_engine_overcounted", [])
                if overcounted:
                    st.markdown("**Factors V1 overcounted:** " + ", ".join(overcounted))

        # Section 5: Side-by-side comparison
        st.markdown("#### Verdict Comparison")
        comp_col1, comp_col2 = st.columns(2)
        with comp_col1:
            st.markdown("**V1 Rule-based**")
            st.markdown(f"Verdict: **{v1_verdict}**")
            st.markdown(f"Points: **{v1_pts}**")
        with comp_col2:
            st.markdown("**V2 Gemini**")
            if gv and gv.get("verdict"):
                st.markdown(f"Verdict: **{v2_verdict}**")
                st.markdown(f"Confidence: **{v2_conf}**")
            else:
                st.markdown("*No V2 assessment*")
        st.markdown(f"**Recommended Action:** {action}")
