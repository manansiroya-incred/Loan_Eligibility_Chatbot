"""
InCred Loan Eligibility Chatbot — Streamlit entry point (Version 1).

Run with:
    streamlit run app.py

Architecture:
    app.py  →  controller/flow_controller.py  →  engine/rules_engine.py
    app.py  →  ui/components.py, ui/chat_renderer.py
    app.py  →  services/document_extractor.py (optional, Gemini-powered)

Session state is the single source of truth.
All widget interactions use the callback pattern — no widget return values in conditionals.
"""

import uuid
import streamlit as st
from pathlib import Path

from controller.flow_controller import (
    process_answer,
    start_opening_batch,
    store_answer,
    get_config,
    MESSAGES,
)
from services.session_logger import (
    init_db as _init_logging_db,
    start_session as _start_session,
    abandon_session as _abandon_session,
    complete_session as _complete_session_db,
    generate_session_report as _generate_report,
    cleanup_orphaned_sessions as _cleanup_orphans,
)
from ui.components import (
    render_input,
    render_loan_type_cards,
    render_tenure_suggestion,
    format_user_answer,
    format_currency,
)
from ui.chat_renderer import (
    render_chat_history,
    render_progress_bar,
)
from services.document_extractor import (
    is_available as gemini_available,
    extract_fields,
    build_confirmation_items,
)


# ─────────────────────────────────────────────────────────────────────────────
# Page config
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="InCred Loan Eligibility",
    page_icon="🏦",
    layout="centered",
    initial_sidebar_state="expanded",
)

# Inject custom CSS
_css_path = Path(__file__).parent / "ui" / "styles.css"
if _css_path.exists():
    st.markdown(f"<style>{_css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Session state initialisation
# ─────────────────────────────────────────────────────────────────────────────

def _init_state():
    defaults = {
        "stage": "greeting",
        "loan_type": None,
        "applicant_data": {},
        "all_rule_results": [],
        "chat_history": [],
        "current_batch": 0,
        "current_question_index": 0,
        "current_question": None,
        "pending_answer": None,
        "answer_submitted": False,
        "tenure_suggestion_pending": False,
        "tenure_suggestion_event": None,
        "progress_batch": 0,
        "progress_total": 5,
        "progress_label": None,
        # Document upload
        "doc_confirm_pending": False,
        "pending_doc_items": [],
        "doc_upload_processed": False,
        # Session logging
        "session_id": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


_init_state()
_init_logging_db()

# Clean up orphaned sessions from previous runs (only once per app load)
if "orphan_cleanup_done" not in st.session_state:
    _cleanup_orphans()
    st.session_state["orphan_cleanup_done"] = True


# ─────────────────────────────────────────────────────────────────────────────
# Chat helpers
# ─────────────────────────────────────────────────────────────────────────────

def _add_bot_message(text: str, **meta):
    msg = {"role": "bot", "content": text}
    msg.update(meta)
    st.session_state["chat_history"].append(msg)


def _add_user_message(text: str, **meta):
    msg = {"role": "user", "content": text}
    msg.update(meta)
    st.session_state["chat_history"].append(msg)


def _add_verdict(verdict_obj: dict):
    st.session_state["chat_history"].append({"role": "verdict", "verdict_obj": verdict_obj})


def _ensure_verdict_persisted():
    """
    Last-resort persistence: if the verdict was shown on screen but
    complete_session failed during compute_verdict, extract the verdict
    from chat_history and write it to the DB now.
    """
    sid = st.session_state.get("session_id")
    if not sid:
        return
    try:
        # Check if the DB already has a verdict for this session
        import sqlite3
        from pathlib import Path
        db_path = Path(__file__).parent / "data" / "sessions.db"
        con = sqlite3.connect(str(db_path), timeout=10)
        row = con.execute(
            "SELECT final_verdict FROM sessions WHERE session_id=?", (sid,)
        ).fetchone()
        con.close()
        if row and row[0] and row[0] != "abandoned":
            return  # already persisted

        # Extract verdict from chat history
        for msg in reversed(st.session_state.get("chat_history", [])):
            if msg.get("role") == "verdict":
                v = msg["verdict_obj"]
                _complete_session_db(
                    sid, v["verdict"], v.get("total_penalty_points", 0),
                    v.get("tier1_failure"),
                )
                # Generate report
                report_path = Path(__file__).parent / "data" / "reports" / f"{sid}.md"
                if not report_path.exists():
                    _generate_report(sid)
                return
    except Exception as e:
        print(f"[app] _ensure_verdict_persisted failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# FlowEvent handler
# ─────────────────────────────────────────────────────────────────────────────

def _apply_flow_event(event: dict):
    """Apply a FlowEvent from the controller to session state."""
    etype = event["type"]

    if etype == "ask_question":
        q = event["question"]
        # Auto-skip if this question is already pre-filled by document upload
        ns = q.get("data_namespace")
        key = q["data_key"]
        data = st.session_state["applicant_data"]
        target = data.get(ns, {}) if ns else data
        if key in target and not key.startswith("_"):
            # Already answered — skip to next question silently
            val = target[key]
            _add_bot_message(q["text"])
            _add_user_message(
                f"{format_user_answer(q, val)} (from document)",
                q_id=q["id"], batch=event["batch"],
                data_key=q["data_key"], data_namespace=q.get("data_namespace"),
                prefilled=True,
            )
            next_evt = process_answer(
                loan_type=st.session_state["loan_type"],
                batch=event["batch"],
                question_index=event["question_index"],
                question=q,
                answer_value=val,
                applicant_data=st.session_state["applicant_data"],
                all_rule_results=st.session_state["all_rule_results"],
            )
            _apply_flow_event(next_evt)
            return

        st.session_state["current_question"] = q
        st.session_state["current_question_index"] = event["question_index"]
        st.session_state["current_batch"] = event["batch"]
        st.session_state["progress_batch"] = event.get("progress_current", 0)
        st.session_state["progress_total"] = event.get("progress_total", 5)
        st.session_state["progress_label"] = event.get("batch_label")
        _add_bot_message(q["text"])
        batch = event["batch"]
        st.session_state["stage"] = "opening" if batch == 0 else f"batch_{batch}"

    elif etype in ("tier1_rejection", "hard_rejection"):
        rejection_obj = {
            "verdict": "rejected",
            "total_penalty_points": 0,
            "main_message": event["message"],
            "failed_rules_summary": [],
            "rule_results": [],
            "tier1_failure": event.get("rule_id"),
            "rejection_message": event["message"],
            "approved_message": None,
            "gemini_verdict": None,
        }
        _add_verdict(rejection_obj)
        st.session_state["stage"] = "ended"
        st.session_state["current_question"] = None
        # Log rejection as completed session
        sid = st.session_state.get("session_id")
        if sid:
            try:
                _complete_session_db(sid, "rejected", 0, event.get("rule_id"))
                _generate_report(sid)
            except Exception:
                pass

    elif etype == "tenure_suggestion":
        st.session_state["tenure_suggestion_pending"] = True
        st.session_state["tenure_suggestion_event"] = event
        st.session_state["current_question"] = None

    elif etype == "verdict":
        _add_verdict(event["verdict"])
        st.session_state["stage"] = "verdict"
        st.session_state["current_question"] = None

    elif etype == "conversation_ended":
        st.session_state["stage"] = "ended"
        st.session_state["current_question"] = None


# ─────────────────────────────────────────────────────────────────────────────
# Process submitted answers
# ─────────────────────────────────────────────────────────────────────────────

def _process_pending_answer():
    if not st.session_state.get("answer_submitted"):
        return
    st.session_state["answer_submitted"] = False
    answer = st.session_state.pop("pending_answer", None)
    if answer is None:
        return

    stage = st.session_state["stage"]

    # ── Document confirmation ────────────────────────────────────────────
    if st.session_state.get("doc_confirm_pending"):
        st.session_state["doc_confirm_pending"] = False
        items = st.session_state.pop("pending_doc_items", [])
        if answer is True and items:
            data = st.session_state["applicant_data"]
            for item in items:
                q_stub = {"data_key": item["data_key"], "data_namespace": item["data_namespace"]}
                store_answer(q_stub, item["value"], data)
            # Store extracted names for address consistency rule (Rule 1)
            extracted_name = next(
                (i["value"] for i in items if i["data_key"] == "full_name"), None
            )
            if extracted_name:
                lt = st.session_state.get("loan_type")
                if lt == "education_loan":
                    co = data.setdefault("co_applicant", {})
                    co.setdefault("_doc_names", []).append(extracted_name)
                else:
                    data.setdefault("_doc_names", []).append(extracted_name)
            _add_user_message("Yes, that's correct")
            _add_bot_message("Got it! I've saved those details. Let's continue.")
        else:
            _add_user_message("No, let me enter manually")
            _add_bot_message("No problem! Please answer the questions as they come up.")
        return

    # ── Loan type selection ──────────────────────────────────────────────
    if stage == "loan_type_selection":
        st.session_state["loan_type"] = answer
        loan_label = "Personal Loan" if answer == "personal_loan" else "Education Loan"
        _add_user_message(loan_label)
        if answer == "education_loan":
            st.session_state["applicant_data"]["student"] = {}
            st.session_state["applicant_data"]["co_applicant"] = {}
        # Start logging session
        sid = str(uuid.uuid4())
        version = "v2" if st.session_state.get("v2_toggle", False) else "v1"
        st.session_state["session_id"] = sid
        st.session_state["applicant_data"]["_session_id"] = sid
        st.session_state["applicant_data"]["_version"] = version
        try:
            _start_session(sid, answer, version)
        except Exception:
            pass
        event = start_opening_batch(answer, st.session_state["applicant_data"])
        _apply_flow_event(event)
        return

    # ── Tenure suggestion response ───────────────────────────────────────
    if st.session_state.get("tenure_suggestion_pending"):
        st.session_state["tenure_suggestion_pending"] = False
        st.session_state.pop("tenure_suggestion_event", None)
        st.session_state["applicant_data"]["tenure_months"] = answer
        _add_user_message(f"{answer} months")
        from controller.flow_controller import compute_verdict
        lt = st.session_state["loan_type"]
        verdict_event = compute_verdict(lt, st.session_state["all_rule_results"],
                                       st.session_state["applicant_data"])
        _apply_flow_event(verdict_event)
        return

    # ── Regular question answer ──────────────────────────────────────────
    if stage in ("opening", "batch_1", "batch_2", "batch_3", "batch_4", "batch_5"):
        q = st.session_state.get("current_question")
        if q is None:
            return
        _add_user_message(
            format_user_answer(q, answer),
            q_id=q["id"],
            batch=st.session_state["current_batch"],
            data_key=q["data_key"],
            data_namespace=q.get("data_namespace"),
        )
        lt = st.session_state["loan_type"]
        batch = st.session_state["current_batch"]
        q_idx = st.session_state["current_question_index"]
        event = process_answer(
            loan_type=lt,
            batch=batch,
            question_index=q_idx,
            question=q,
            answer_value=answer,
            applicant_data=st.session_state["applicant_data"],
            all_rule_results=st.session_state["all_rule_results"],
        )
        _apply_flow_event(event)
        return


# Process any pending answer FIRST (before rendering)
_process_pending_answer()


# ─────────────────────────────────────────────────────────────────────────────
# Edit / rollback handler
# ─────────────────────────────────────────────────────────────────────────────

def _handle_edit_rollback():
    """If user clicked an Edit button, roll back to that question."""
    edit_idx = st.session_state.pop("_edit_chat_index", None)
    if edit_idx is None:
        return

    chat = st.session_state["chat_history"]
    data = st.session_state["applicant_data"]

    # The user message is at edit_idx. The bot question for it is at edit_idx - 1.
    # We keep everything BEFORE the bot question (i.e., up to edit_idx - 1).
    keep_up_to = edit_idx - 1  # exclusive — this is the bot question, remove it too

    # Collect all data_keys to remove (from the edited answer onward)
    removed_batches = set()
    for msg in chat[edit_idx:]:
        if msg.get("role") == "user" and "data_key" in msg:
            dk = msg["data_key"]
            ns = msg.get("data_namespace")
            batch = msg.get("batch", 0)
            removed_batches.add(batch)
            # Remove from applicant_data
            if ns:
                sub = data.get(ns, {})
                sub.pop(dk, None)
            else:
                data.pop(dk, None)

    # Clear ALL derived values (keys starting with _) — they'll be recalculated
    for key in [k for k in data if isinstance(k, str) and k.startswith("_")]:
        del data[key]
    for ns_key in ("student", "co_applicant"):
        sub = data.get(ns_key, {})
        for key in [k for k in sub if isinstance(k, str) and k.startswith("_")]:
            del sub[key]

    # Clear rule results — they'll be re-evaluated as batches complete
    st.session_state["all_rule_results"] = []

    # Truncate chat history
    st.session_state["chat_history"] = chat[:keep_up_to]

    # Find the question to re-present
    edited_msg = chat[edit_idx]
    q_id = edited_msg.get("q_id")
    batch = edited_msg.get("batch", 0)

    if q_id:
        from controller.question_bank import get_question
        q = get_question(q_id)
        if q:
            # Re-present this question
            st.session_state["current_question"] = q
            st.session_state["current_batch"] = batch
            # Find the question's index within its batch
            from controller.question_bank import get_active_questions_for_batch
            lt = st.session_state["loan_type"]
            batch_qs = get_active_questions_for_batch(lt, batch, data)
            q_idx = next((i for i, bq in enumerate(batch_qs) if bq["id"] == q_id), 0)
            st.session_state["current_question_index"] = q_idx
            st.session_state["stage"] = "opening" if batch == 0 else f"batch_{batch}"
            # Re-add the bot question
            _add_bot_message(q["text"])
            # Reset any pending states
            st.session_state["tenure_suggestion_pending"] = False
            st.session_state["doc_confirm_pending"] = False


_handle_edit_rollback()


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────

_ACTIVE_STAGES = ("opening", "batch_1", "batch_2", "batch_3", "batch_4", "batch_5")

with st.sidebar:
    # ── Branding ─────────────────────────────────────────────────────────
    st.markdown(
        """
        <div style="text-align:center; padding: 1rem 0 0.5rem;">
            <div style="font-size:2.2rem;">🏦</div>
            <div style="font-size:1.1rem; font-weight:700; color:#1B3A6B;">InCred Finance</div>
            <div style="font-size:0.8rem; color:#6C757D;">Loan Eligibility Check</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("---")

    # ── Start Over ───────────────────────────────────────────────────────
    if st.button("Start over", key="sidebar_new_chat", use_container_width=True):
        # Persist verdict if session completed
        _ensure_verdict_persisted()
        sid = st.session_state.get("session_id")
        if sid:
            try:
                _abandon_session(sid)  # no-op if verdict already exists
                # Generate report if one doesn't exist yet
                from pathlib import Path as _P
                if not (_P(__file__).parent / "data" / "reports" / f"{sid}.md").exists():
                    _generate_report(sid)
            except Exception:
                pass
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

    # ── Version toggle (V1/V2) — per spec ────────────────────────────────
    st.markdown("")
    v2_col1, v2_col2 = st.columns([3, 1])
    with v2_col1:
        v2_active = st.session_state.get("v2_toggle", False)
        st.caption("V2 Gemini-assisted" if v2_active else "V1 Rule-based")
    with v2_col2:
        st.toggle("V2", value=False, disabled=False, key="v2_toggle",
                  help="Enable Gemini LLM assessment alongside rule-based verdict")

    # ── Session ID ────────────────────────────────────────────────────────
    _sidebar_sid = st.session_state.get("session_id")
    if _sidebar_sid:
        st.caption(f"Session: `{_sidebar_sid[:8]}`")

    # ── How it works — per spec ──────────────────────────────────────────
    st.markdown("---")
    with st.expander("How it works"):
        st.markdown(
            "This chatbot checks your indicative loan eligibility by asking "
            "a series of questions about your personal, employment, and financial "
            "details. Your answers are evaluated against InCred's lending criteria "
            "to give you an instant assessment — Approved, Under Review, or Not "
            "Eligible. You can also upload documents (PAN, Aadhaar, payslips, etc.) "
            "to speed up the process. All verdicts are indicative only and subject "
            "to final document verification."
        )

    # ── Session info ─────────────────────────────────────────────────────
    stage = st.session_state["stage"]
    lt = st.session_state.get("loan_type")

    if lt:
        st.markdown("---")
        loan_label = "Personal Loan" if lt == "personal_loan" else "Education Loan"
        batch = st.session_state.get("progress_batch", 0)
        total = st.session_state.get("progress_total", 5)
        batch_label = st.session_state.get("progress_label", "")

        st.markdown(f"**Loan type:** {loan_label}")
        if st.session_state.get("applicant_data", {}).get("_version") == "v2":
            st.info("V2 mode — Gemini will also evaluate after all questions", icon="🤖")
        if stage in _ACTIVE_STAGES and batch >= 1:
            st.progress(batch / total)
            st.caption(f"Step {batch} of {total}" + (f" — {batch_label}" if batch_label else ""))
        elif stage in ("verdict", "ended"):
            st.caption("Assessment complete")

    # ── Document Upload ──────────────────────────────────────────────────
    # Per spec: "A user may upload a document at any point during the conversation."
    # Accepted: POI/POA (PAN, Aadhaar, Passport, Voter ID, DL, Utility bill,
    #           Rental agreement) + Payslip, Bank statement, and EL-specific docs.
    # Gemini identifies the document type automatically — no doc-type selector needed.
    if lt and stage in _ACTIVE_STAGES:
        st.markdown("---")
        st.markdown("**Upload a document**")
        st.caption(
            "Upload any POI, POA, payslip, bank statement"
            + (", admission letter, fee structure, or marksheet" if lt == "education_loan" else "")
            + " to pre-fill answers."
        )

        if gemini_available():
            uploaded_file = st.file_uploader(
                "Upload a document",
                type=["png", "jpg", "jpeg", "pdf", "webp"],
                key="doc_uploader",
                label_visibility="collapsed",
            )

            if uploaded_file is not None and not st.session_state.get("doc_upload_processed"):
                # Mark as processed IMMEDIATELY to prevent re-triggers on reruns
                st.session_state["doc_upload_processed"] = True
                file_bytes = uploaded_file.read()
                mime = uploaded_file.type or "image/png"

                with st.spinner("Reading your document..."):
                    extracted = extract_fields(file_bytes, lt, mime)

                if "error" in extracted:
                    st.error(f"Could not read document: {extracted['error']}")
                else:
                    doc_type_name = extracted.get("document_type", "document")
                    items = build_confirmation_items(
                        extracted, lt, st.session_state["applicant_data"]
                    )
                    if items:
                        lines = []
                        for item in items:
                            val = item["value"]
                            if isinstance(val, (int, float)) and item["data_key"] in (
                                "net_monthly_salary", "total_existing_emi",
                                "total_course_fee", "net_monthly_income",
                            ):
                                val = format_currency(val)
                            lines.append(f"**{item['field_label']}**: {val}")
                        confirm_text = (
                            f"I found the following from your {doc_type_name}:\n\n"
                            + "\n".join(lines)
                            + "\n\nAre these details correct?"
                        )
                        _add_bot_message(confirm_text)
                        st.session_state["doc_confirm_pending"] = True
                        st.session_state["pending_doc_items"] = items
                        st.rerun()
                    else:
                        st.info("No new fields could be extracted from this document.")

            if uploaded_file is None and st.session_state.get("doc_upload_processed"):
                st.session_state["doc_upload_processed"] = False
        else:
            st.caption("Add a Gemini API key to `.env` to enable document upload.")

    # ── Footer ───────────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown(
        '<div style="text-align:center; font-size:0.75rem; color:#999;">'
        'v1.0 &middot; Rule-based engine</div>',
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# MAIN CONTENT
# ─────────────────────────────────────────────────────────────────────────────

stage = st.session_state["stage"]

# ── Greeting ─────────────────────────────────────────────────────────────────
if stage == "greeting":
    _add_bot_message(MESSAGES["greeting"])
    st.session_state["stage"] = "loan_type_selection"
    stage = "loan_type_selection"

# ── Progress bar (batches 1-5 only) ─────────────────────────────────────────
if stage.startswith("batch_"):
    render_progress_bar(
        st.session_state["progress_batch"],
        st.session_state["progress_total"],
        st.session_state["progress_label"],
    )

# ── Chat history ─────────────────────────────────────────────────────────────
with st.container():
    st.markdown('<div class="chat-container">', unsafe_allow_html=True)
    _is_active = stage in ("opening", "batch_1", "batch_2", "batch_3", "batch_4", "batch_5")
    render_chat_history(st.session_state["chat_history"], allow_edit=_is_active)
    st.markdown('</div>', unsafe_allow_html=True)

# ── Input panel ──────────────────────────────────────────────────────────────

if stage == "loan_type_selection":
    render_loan_type_cards()

elif st.session_state.get("doc_confirm_pending"):
    # Document confirmation buttons
    from ui.components import _submit_answer
    col1, col2, _ = st.columns([1, 1, 2])
    with col1:
        st.button("Yes, correct", key="doc_yes", on_click=_submit_answer, args=(True,),
                  use_container_width=True)
    with col2:
        st.button("No, enter manually", key="doc_no", on_click=_submit_answer, args=(False,),
                  use_container_width=True)

elif stage in _ACTIVE_STAGES:
    q = st.session_state.get("current_question")
    if q is not None:
        render_input(q)

elif st.session_state.get("tenure_suggestion_pending"):
    te = st.session_state.get("tenure_suggestion_event", {})
    render_tenure_suggestion(
        message=te.get("message", ""),
        suggested=te.get("suggested_tenure", 36),
        current=te.get("current_tenure", 60),
    )

elif stage in ("verdict", "ended"):
    # Show improvement plan for rejected/manual_review V2 sessions
    _app_data = st.session_state.get("applicant_data", {})
    if _app_data.get("_version") == "v2" and "improvement_plan" not in st.session_state:
        # Check if the verdict warrants an improvement plan
        for _msg in reversed(st.session_state.get("chat_history", [])):
            if _msg.get("role") == "verdict":
                _vobj = _msg["verdict_obj"]
                if _vobj.get("verdict") in ("rejected", "manual_review"):
                    try:
                        from services.gemini_verdict import get_improvement_plan
                        _failed = [r for r in _vobj.get("rule_results", [])
                                   if r.get("penalty_points", 0) > 0 or r.get("outcome") == "fail"]
                        _plan = get_improvement_plan(
                            _app_data, _failed,
                            st.session_state.get("loan_type", "personal_loan"),
                            {},  # config not critical for improvement plan
                        )
                        st.session_state["improvement_plan"] = _plan
                    except Exception:
                        st.session_state["improvement_plan"] = None
                else:
                    st.session_state["improvement_plan"] = None
                break

    _imp_plan = st.session_state.get("improvement_plan")
    if _imp_plan and not _imp_plan.get("error"):
        with st.expander("What can I do to become eligible?", expanded=False):
            summary = _imp_plan.get("summary", "")
            if summary:
                st.markdown(summary)
            timeline = _imp_plan.get("estimated_reapply_timeline", "")
            if timeline:
                st.info(f"Estimated time to reapply: **{timeline}**")
            improvements = _imp_plan.get("improvements", [])
            for imp in improvements:
                st.markdown(
                    f'<div class="improvement-item">'
                    f'<div class="area">{imp.get("area", "")}</div>'
                    f'<div class="detail"><strong>Current:</strong> {imp.get("current", "")}</div>'
                    f'<div class="detail"><strong>Needed:</strong> {imp.get("needed", "")}</div>'
                    f'<div class="detail"><strong>Suggestion:</strong> {imp.get("suggestion", "")}</div>'
                    f'<div class="detail"><strong>Timeline:</strong> {imp.get("timeline", "")}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    # Show report path if available
    sid = st.session_state.get("session_id")
    if sid:
        st.caption(f"Session logged. Report: `data/reports/{sid}.md`")
    st.markdown("---")
    if st.button("Start a new check", key="restart"):
        # Ensure verdict is persisted before clearing state
        _ensure_verdict_persisted()
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

# ── Auto-scroll to bottom ────────────────────────────────────────────────────
st.markdown(
    '<div id="scroll-anchor"></div>'
    "<script>"
    "var anchor = document.getElementById('scroll-anchor');"
    "if(anchor){ anchor.scrollIntoView({behavior:'smooth'}); }"
    "</script>",
    unsafe_allow_html=True,
)
