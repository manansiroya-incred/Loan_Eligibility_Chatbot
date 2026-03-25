"""
Session logging — persists every chatbot conversation to SQLite.

Captures: every question asked, every answer given, every rule evaluation
with inputs and outcome, every derived calculation with inputs and result,
and the final verdict. Enables full session replay and audit.

Database: data/sessions.db (created automatically on first run).
Reports:  data/reports/{session_id}.md

All functions open/close their own connection. All wrapped in try/except.
A logging failure never crashes the chatbot.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

_DB_DIR = Path(__file__).resolve().parent.parent / "data"
_DB_PATH = _DB_DIR / "sessions.db"
_REPORTS_DIR = _DB_DIR / "reports"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn():
    _DB_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(str(_DB_PATH), timeout=10)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=5000")
    return con


# ─────────────────────────────────────────────────────────────────────────────
# Schema creation
# ─────────────────────────────────────────────────────────────────────────────

def init_db() -> None:
    """Create all tables if they do not exist. Idempotent."""
    try:
        con = _conn()
        cur = con.cursor()
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id          TEXT PRIMARY KEY,
                loan_type           TEXT NOT NULL,
                started_at          TEXT NOT NULL,
                completed_at        TEXT,
                version             TEXT NOT NULL DEFAULT 'v1',
                final_verdict       TEXT,
                total_penalty_points INTEGER,
                tier1_failure_rule  TEXT
            );

            CREATE TABLE IF NOT EXISTS question_answers (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id          TEXT NOT NULL,
                question_id         TEXT NOT NULL,
                question_text       TEXT NOT NULL,
                batch_number        INTEGER NOT NULL,
                answer_value        TEXT NOT NULL,
                answer_display      TEXT NOT NULL,
                was_prefilled       INTEGER NOT NULL DEFAULT 0,
                prefill_confirmed   INTEGER,
                answered_at         TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
            );

            CREATE TABLE IF NOT EXISTS derived_calculations (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id          TEXT NOT NULL,
                batch_number        INTEGER NOT NULL,
                calc_name           TEXT NOT NULL,
                inputs              TEXT NOT NULL,
                result              REAL,
                calculated_at       TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
            );

            CREATE TABLE IF NOT EXISTS rule_evaluations (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id          TEXT NOT NULL,
                batch_number        INTEGER NOT NULL,
                rule_id             TEXT NOT NULL,
                tier                INTEGER NOT NULL,
                rule_name           TEXT NOT NULL,
                inputs_used         TEXT NOT NULL,
                outcome             TEXT NOT NULL,
                penalty_points      INTEGER NOT NULL DEFAULT 0,
                cumulative_points   INTEGER NOT NULL,
                rejection_message   TEXT,
                evaluated_at        TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
            );

            CREATE TABLE IF NOT EXISTS batch_summaries (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id          TEXT NOT NULL,
                batch_number        INTEGER NOT NULL,
                batch_label         TEXT NOT NULL,
                rules_evaluated     TEXT NOT NULL,
                tier1_failure       TEXT,
                points_this_batch   INTEGER NOT NULL DEFAULT 0,
                cumulative_points   INTEGER NOT NULL DEFAULT 0,
                batch_outcome       TEXT NOT NULL,
                completed_at        TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
            );
        """)
        # V2 columns — safe migration (ALTER fails silently if column exists)
        for col in ("gemini_verdict TEXT", "gemini_verdict_error TEXT"):
            try:
                con.execute(f"ALTER TABLE sessions ADD COLUMN {col}")
            except Exception:
                pass  # column already exists
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] init_db failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Session lifecycle
# ─────────────────────────────────────────────────────────────────────────────

def start_session(session_id: str, loan_type: str, version: str = "v1") -> None:
    try:
        con = _conn()
        con.execute(
            "INSERT INTO sessions (session_id, loan_type, started_at, version) VALUES (?, ?, ?, ?)",
            (session_id, loan_type, _now(), version),
        )
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] start_session failed: {e}")


def complete_session(
    session_id: str,
    final_verdict: str,
    total_penalty_points: int,
    tier1_failure_rule: str | None = None,
    gemini_verdict_json: str | None = None,
    gemini_verdict_error: str | None = None,
) -> None:
    """Mark session as complete. Retries once on failure since this is critical."""
    import time
    for attempt in range(2):
        try:
            con = _conn()
            con.execute(
                "UPDATE sessions SET completed_at=?, final_verdict=?, "
                "total_penalty_points=?, tier1_failure_rule=?, "
                "gemini_verdict=?, gemini_verdict_error=? WHERE session_id=?",
                (_now(), final_verdict, total_penalty_points, tier1_failure_rule,
                 gemini_verdict_json, gemini_verdict_error, session_id),
            )
            con.commit()
            con.close()
            return  # success
        except Exception as e:
            print(f"[session_logger] complete_session attempt {attempt+1} failed: {e}")
            if attempt == 0:
                time.sleep(0.2)  # brief pause before retry


def abandon_session(session_id: str) -> None:
    """Mark a session as abandoned — but only if it hasn't already reached a verdict."""
    try:
        con = _conn()
        con.execute(
            "UPDATE sessions SET completed_at=?, final_verdict='abandoned' "
            "WHERE session_id=? AND final_verdict IS NULL",
            (_now(), session_id),
        )
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] abandon_session failed: {e}")


def update_last_batch_outcome(session_id: str, outcome: str) -> None:
    """Update the last batch_summary row's outcome (e.g. to 'verdict_reached')."""
    try:
        con = _conn()
        con.execute(
            "UPDATE batch_summaries SET batch_outcome=? "
            "WHERE session_id=? AND batch_number = ("
            "  SELECT MAX(batch_number) FROM batch_summaries WHERE session_id=?"
            ")",
            (outcome, session_id, session_id),
        )
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] update_last_batch_outcome failed: {e}")


def cleanup_orphaned_sessions() -> None:
    """Mark any sessions without a verdict as abandoned and generate reports.

    Called at app startup to handle sessions left behind by page reloads
    or browser tab closes.
    """
    try:
        con = _conn()
        rows = con.execute(
            "SELECT session_id FROM sessions "
            "WHERE final_verdict IS NULL AND completed_at IS NULL"
        ).fetchall()
        con.close()

        for (sid,) in rows:
            abandon_session(sid)
            # Generate report for the abandoned session
            report_path = _REPORTS_DIR / f"{sid}.md"
            if not report_path.exists():
                generate_session_report(sid)
    except Exception as e:
        print(f"[session_logger] cleanup_orphaned_sessions failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Row-level logging
# ─────────────────────────────────────────────────────────────────────────────

def log_answer(
    session_id: str,
    question_id: str,
    question_text: str,
    batch_number: int,
    answer_value,
    answer_display: str,
    was_prefilled: int = 0,
    prefill_confirmed: int | None = None,
) -> None:
    try:
        # Multi-select answers: store as JSON array string
        if isinstance(answer_value, list):
            stored_value = json.dumps(answer_value)
        else:
            stored_value = str(answer_value)
        con = _conn()
        con.execute(
            "INSERT INTO question_answers "
            "(session_id, question_id, question_text, batch_number, "
            "answer_value, answer_display, was_prefilled, prefill_confirmed, answered_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, question_id, question_text, batch_number,
             stored_value, answer_display, was_prefilled, prefill_confirmed, _now()),
        )
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] log_answer failed: {e}")


def log_derived_calculation(
    session_id: str,
    batch_number: int,
    calc_name: str,
    inputs_dict: dict,
    result: float | None,
) -> None:
    try:
        con = _conn()
        con.execute(
            "INSERT INTO derived_calculations "
            "(session_id, batch_number, calc_name, inputs, result, calculated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, batch_number, calc_name, json.dumps(inputs_dict), result, _now()),
        )
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] log_derived_calculation failed: {e}")


def log_rule_evaluation(
    session_id: str,
    batch_number: int,
    rule_id: str,
    tier: int,
    rule_name: str,
    inputs_used: dict,
    outcome: str,
    penalty_points: int,
    cumulative_points: int,
    rejection_message: str | None = None,
) -> None:
    try:
        con = _conn()
        con.execute(
            "INSERT INTO rule_evaluations "
            "(session_id, batch_number, rule_id, tier, rule_name, inputs_used, "
            "outcome, penalty_points, cumulative_points, rejection_message, evaluated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, batch_number, rule_id, tier, rule_name,
             json.dumps(inputs_used), outcome, penalty_points,
             cumulative_points, rejection_message, _now()),
        )
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] log_rule_evaluation failed: {e}")


def log_batch_summary(
    session_id: str,
    batch_number: int,
    batch_label: str,
    rule_ids: list[str],
    tier1_failure: str | None,
    points_this_batch: int,
    cumulative_points: int,
    batch_outcome: str,
) -> None:
    try:
        con = _conn()
        con.execute(
            "INSERT INTO batch_summaries "
            "(session_id, batch_number, batch_label, rules_evaluated, "
            "tier1_failure, points_this_batch, cumulative_points, batch_outcome, completed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, batch_number, batch_label, json.dumps(rule_ids),
             tier1_failure, points_this_batch, cumulative_points, batch_outcome, _now()),
        )
        con.commit()
        con.close()
    except Exception as e:
        print(f"[session_logger] log_batch_summary failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Indian currency formatter
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_inr(amount) -> str:
    """Format number as Indian rupees: ₹12,34,567"""
    try:
        amount = int(float(amount))
    except (ValueError, TypeError):
        return str(amount)
    if amount < 0:
        return f"-₹{_fmt_inr(-amount)[1:]}"
    s = str(amount)
    if len(s) <= 3:
        return f"₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    parts = []
    while rest:
        parts.append(rest[-2:])
        rest = rest[:-2]
    parts.reverse()
    return "₹" + ",".join(parts) + "," + last3


# ─────────────────────────────────────────────────────────────────────────────
# Report generator
# ─────────────────────────────────────────────────────────────────────────────

def generate_session_report(session_id: str) -> str | None:
    """
    Read all tables for this session, assemble a Markdown report,
    save to data/reports/{session_id}.md, return the file path.
    """
    try:
        con = _conn()
        con.row_factory = sqlite3.Row

        # Fetch session
        session = con.execute(
            "SELECT * FROM sessions WHERE session_id=?", (session_id,)
        ).fetchone()
        if not session:
            con.close()
            return None

        # Fetch all related rows
        answers = con.execute(
            "SELECT * FROM question_answers WHERE session_id=? ORDER BY id",
            (session_id,),
        ).fetchall()
        derivations = con.execute(
            "SELECT * FROM derived_calculations WHERE session_id=? ORDER BY id",
            (session_id,),
        ).fetchall()
        rules = con.execute(
            "SELECT * FROM rule_evaluations WHERE session_id=? ORDER BY id",
            (session_id,),
        ).fetchall()
        batches = con.execute(
            "SELECT * FROM batch_summaries WHERE session_id=? ORDER BY batch_number",
            (session_id,),
        ).fetchall()
        con.close()

        # Build report
        lines = []
        _w = lines.append

        # ── Header ───────────────────────────────────────────────────────
        loan_label = "Personal Loan" if session["loan_type"] == "personal_loan" else "Education Loan"
        verdict_label = (session["final_verdict"] or "N/A").upper().replace("_", " ")

        _w("# Loan Eligibility Session Report\n")
        _w(f"**Loan type:** {loan_label}  ")
        _w(f"**Session ID:** `{session_id}`  ")
        _w(f"**Started:** {session['started_at']}  ")
        _w(f"**Completed:** {session['completed_at'] or 'N/A'}  ")
        _w(f"**Version:** {session['version'].upper()} (Rule-based)  ")
        _w(f"**Final verdict:** {verdict_label}  ")
        pts = session["total_penalty_points"]
        if pts is not None:
            _w(f"**Total penalty points:** {pts}  ")
        t1 = session["tier1_failure_rule"]
        if t1:
            _w(f"**Tier 1 failure:** {t1}  ")
        _w("")

        # ── Group data by batch ──────────────────────────────────────────
        batch_numbers = sorted(set(
            [a["batch_number"] for a in answers]
            + [b["batch_number"] for b in batches]
        ))

        for bn in batch_numbers:
            b_answers = [a for a in answers if a["batch_number"] == bn]
            b_derivs = [d for d in derivations if d["batch_number"] == bn]
            b_rules = [r for r in rules if r["batch_number"] == bn]
            b_summary = next((b for b in batches if b["batch_number"] == bn), None)

            label = b_summary["batch_label"] if b_summary else f"Batch {bn}"

            # Handle skipped batches with a short note
            if b_summary and b_summary["batch_outcome"] == "skipped":
                _w("---\n")
                _w(f"## Batch {bn} — {label}\n")
                # Find loan amount from opening questions for context
                loan_amt = None
                for a in answers:
                    if a["question_id"] in ("EL-Q01", "PL-Q01"):
                        try:
                            loan_amt = float(a["answer_value"])
                        except Exception:
                            pass
                        break
                amt_str = _fmt_inr(str(int(loan_amt))) if loan_amt else "N/A"
                _w(f"**Skipped** — Loan amount {amt_str} is below the collateral "
                   f"requirement threshold. Collateral questions not applicable.\n")
                _w("")
                continue

            if bn == 0:
                _w("---\n")
                _w("## Opening Questions\n")
            else:
                _w("---\n")
                _w(f"## Batch {bn} — {label}\n")

            # Questions & Answers
            _w("### Questions and Answers\n")
            _w("| Question | Answer | Source |")
            _w("|---|---|---|")
            for a in b_answers:
                source = "Manual"
                if a["was_prefilled"]:
                    source = "Prefilled — confirmed" if a["prefill_confirmed"] else "Prefilled — overridden"
                display = a["answer_display"]
                # Format currency values
                if any(kw in a["question_id"].lower() for kw in ("salary", "emi", "amount", "fee", "income")):
                    try:
                        display = _fmt_inr(a["answer_value"])
                    except Exception:
                        pass
                _w(f"| {a['question_text']} | {display} | {source} |")
            _w("")

            # Derivations
            _w("### Derivations\n")
            if b_derivs:
                _w("| Calculation | Inputs | Result |")
                _w("|---|---|---|")
                for d in b_derivs:
                    inputs = json.loads(d["inputs"])
                    inputs_str = ", ".join(f"{k}: {v}" for k, v in inputs.items())
                    result = d["result"]
                    calc = d["calc_name"]
                    _PERCENTAGE_CALCS = (
                        "foir", "total_obligations_ratio", "coapplicant_foir",
                        "el_total_obligations_ratio", "co_total_obligations_ratio",
                    )
                    _MULTIPLE_CALCS = ("loan_to_income_ratio", "loan_to_course_fee_ratio")
                    if result is not None:
                        if calc in _PERCENTAGE_CALCS:
                            result_str = f"{result:.1%}"
                        elif calc in _MULTIPLE_CALCS:
                            result_str = f"{result:.2f}×"
                        elif abs(result) < 1:
                            result_str = f"{result:.1%}"
                        else:
                            result_str = f"{result:,.2f}"
                    else:
                        result_str = "N/A"
                    _w(f"| {d['calc_name']} | {inputs_str} | {result_str} |")
            else:
                _w("No derivations triggered after this batch.\n")
            _w("")

            # Rules Evaluated
            _w("### Rules Evaluated\n")
            if b_rules:
                _w("| Rule ID | Rule Name | What Was Checked | Outcome | Points |")
                _w("|---|---|---|---|---|")
                for r in b_rules:
                    inputs = json.loads(r["inputs_used"])
                    inputs_str = ", ".join(f"{k}={v}" for k, v in inputs.items())
                    outcome = r["outcome"]
                    if outcome == "pass":
                        outcome_icon = "✅ Pass"
                    elif outcome == "borderline":
                        outcome_icon = "⚠️ Borderline"
                    elif outcome == "fail":
                        outcome_icon = "❌ Fail"
                    elif outcome == "hard_reject":
                        outcome_icon = "🛑 Hard Reject"
                    elif outcome == "suggestion":
                        outcome_icon = "💡 Suggestion"
                    elif outcome == "skipped":
                        outcome_icon = "⏭️ Skipped"
                    else:
                        outcome_icon = outcome
                    p = r["penalty_points"]
                    pts_str = f"+{p}" if p > 0 else (f"\u2212{abs(p)}" if p < 0 else "0")
                    _w(f"| {r['rule_id']} | {r['rule_name']} | {inputs_str} | {outcome_icon} | {pts_str} |")

                # Batch points summary
                if b_summary:
                    _w(f"\n**Penalty points this batch: {b_summary['points_this_batch']} "
                       f"| Running total: {b_summary['cumulative_points']}**\n")
            else:
                _w("No rules evaluated in this batch.\n")
            _w("")

            # Batch Result
            if b_summary:
                _w("### Batch Result\n")
                outcome = b_summary["batch_outcome"]
                if outcome == "continued":
                    _w("Status: Continued to next batch  ")
                    _w("Tier 1 failures: None\n")
                elif outcome == "rejected":
                    t1f = b_summary["tier1_failure"] or "unknown"
                    _w(f"Status: ❌ REJECTED at this batch  ")
                    _w(f"Tier 1 failure: {t1f}  ")
                    _w("Conversation ended here. Remaining batches not evaluated.\n")
                elif outcome == "verdict_reached":
                    _w("Status: All batches complete — verdict computed\n")
                elif outcome == "skipped":
                    _w("Status: Skipped (conditions not met)\n")
                _w("")

        # ── Verdict Summary ──────────────────────────────────────────────
        _w("---\n")
        verdict = session["final_verdict"]
        if verdict == "abandoned":
            _w("## Session Abandoned\n")
            _w(f"User restarted the conversation.  ")
            _w(f"Questions answered before abandonment: {len(answers)}  ")
            if answers:
                _w(f"Last question answered: {answers[-1]['question_id']}  ")
            _w("Verdict: Not reached\n")
        else:
            _w("## Verdict Summary\n")
            _w("| | |")
            _w("|---|---|")
            _w(f"| Final verdict | {verdict_label} |")
            t1_rule = session["tier1_failure_rule"]
            if t1_rule:
                _w(f"| Tier 1 failure | {t1_rule} |")
                _w("| Verdict threshold | N/A — Tier 1 hard rejection (points not applicable) |")
            elif pts is not None:
                _w(f"| Total penalty points | {pts} |")
                if pts <= 2:
                    _w("| Verdict threshold | 0–2 points = Approved |")
                elif pts <= 5:
                    _w("| Verdict threshold | 3–5 points = Manual review |")
                else:
                    _w("| Verdict threshold | 6+ points = Rejected |")
            _w("")

            # Penalty breakdown — includes negative-point rules (skip for T1 rejections)
            penalised = [r for r in rules if r["penalty_points"] != 0]
            if penalised and not t1_rule:
                _w("### Penalty Points Breakdown\n")
                _w("| Rule | Rule Name | Points | Reason |")
                _w("|---|---|---|---|")
                for r in penalised:
                    p = r["penalty_points"]
                    p_str = f"+{p}" if p > 0 else f"\u2212{abs(p)}"
                    _w(f"| {r['rule_id']} | {r['rule_name']} | {p_str} | {r['outcome']} |")
                _w("")

            # Passed rules
            passed = [r["rule_id"] for r in rules if r["outcome"] == "pass"]
            if passed:
                _w("### Rules That Passed (0 points)\n")
                _w(", ".join(passed) + "\n")

            # Skipped rules
            skipped = [r for r in rules if r["outcome"] == "skipped"]
            if skipped:
                _w("### Rules Skipped\n")
                for r in skipped:
                    _w(f"- {r['rule_id']} — {r['rule_name']}")
                _w("")

        # ── V2 Gemini Assessment (if present) ──────────────────────────
        gemini_raw = session["gemini_verdict"] if "gemini_verdict" in session.keys() else None
        if gemini_raw:
            try:
                gv = json.loads(gemini_raw)
                _w("---\n")
                _w("## V2 Gemini Assessment\n")
                gv_verdict = (gv.get("verdict") or "N/A").upper().replace("_", " ")
                _w(f"**Verdict:** {gv_verdict}  ")
                _w(f"**Confidence:** {(gv.get('confidence') or 'N/A').capitalize()}  \n")
                _w(f"**Reasoning:**  ")
                _w(f"{gv.get('reasoning', 'N/A')}\n")
                strengths = gv.get("key_strengths", [])
                if strengths:
                    _w("**Key strengths:**")
                    for s in strengths:
                        _w(f"- {s}")
                    _w("")
                concerns = gv.get("key_concerns", [])
                if concerns:
                    _w("**Key concerns:**")
                    for c in concerns:
                        _w(f"- {c}")
                    _w("")
                agrees = gv.get("agreement_with_rules_engine", True)
                _w(f"**Agreement with rules engine:** {'Yes' if agrees else 'No'}  ")
                if not agrees:
                    _w(f"**Disagreement explanation:** {gv.get('disagreement_explanation', 'N/A')}  ")
                missed = gv.get("factors_rules_engine_missed", [])
                if missed:
                    _w("\n**Factors rules engine missed:**")
                    for m in missed:
                        _w(f"- {m}")
                overcounted = gv.get("factors_rules_engine_overcounted", [])
                if overcounted:
                    _w("\n**Factors rules engine overcounted:**")
                    for o in overcounted:
                        _w(f"- {o}")
                _w("")
            except (json.JSONDecodeError, TypeError):
                pass  # malformed gemini_verdict — skip section

        # ── Save report ──────────────────────────────────────────────────
        _REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        report_text = "\n".join(lines)
        report_path = _REPORTS_DIR / f"{session_id}.md"
        report_path.write_text(report_text, encoding="utf-8")
        return str(report_path)

    except Exception as e:
        print(f"[session_logger] generate_session_report failed: {e}")
        return None
