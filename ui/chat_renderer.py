"""
Chat renderer — turns the session_state chat history into HTML bubbles.

Chat history is stored as a list of dicts in st.session_state["chat_history"]:
    {"role": "bot",  "content": "Hello! ..."}
    {"role": "user", "content": "Personal Loan"}
    {"role": "bot",  "content": "How much ...", "widget": "slider"}
    {"role": "verdict", "verdict_obj": {...}}
"""

import streamlit as st

from ui.components import format_currency


# ─────────────────────────────────────────────────────────────────────────────
# Progress bar
# ─────────────────────────────────────────────────────────────────────────────

def render_progress_bar(current_batch: int, total_batches: int, label: str | None):
    """
    Show a thin progress bar above the chat.
    Only displayed for batches 1-5 (not batch 0 / opening).
    """
    if current_batch < 1:
        return

    pct = int((current_batch / total_batches) * 100)
    label_text = f"Step {current_batch} of {total_batches}"
    if label:
        label_text += f" &mdash; {label}"

    st.markdown(
        f"""
        <div class="progress-bar-container">
            <div class="progress-bar-label">{label_text}</div>
            <div class="progress-track">
                <div class="progress-fill" style="width:{pct}%"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Chat bubble rendering
# ─────────────────────────────────────────────────────────────────────────────

def render_chat_history(chat_history: list, allow_edit: bool = False):
    """
    Render the entire chat history as HTML bubbles.
    If allow_edit=True, user answer bubbles get a small Edit button.
    """
    for idx, msg in enumerate(chat_history):
        role = msg.get("role")
        if role == "bot":
            _render_bot_bubble(msg["content"])
        elif role == "user":
            has_q_meta = "q_id" in msg
            _render_user_bubble(msg["content"])
            # Show edit button for answered questions (not doc confirmations, not loan type)
            if allow_edit and has_q_meta:
                st.button(
                    "Edit",
                    key=f"edit_{idx}",
                    on_click=_on_edit_click,
                    args=(idx,),
                    type="secondary",
                )
        elif role == "verdict":
            _render_verdict_card(msg["verdict_obj"])


def _on_edit_click(chat_index: int):
    """Callback when an Edit button is clicked — sets rollback target."""
    st.session_state["_edit_chat_index"] = chat_index


def _render_bot_bubble(text: str):
    st.markdown(
        f"""
        <div class="bot-row">
            <div class="bot-avatar">&#129302;</div>
            <div class="bot-bubble">{text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_user_bubble(text: str):
    st.markdown(
        f"""
        <div class="user-row">
            <div class="user-bubble">{text}</div>
            <div class="user-avatar">&#128100;</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Verdict card
# ─────────────────────────────────────────────────────────────────────────────

def _render_verdict_card(verdict_obj: dict):
    """Render the final eligibility verdict as a styled card."""
    verdict = verdict_obj.get("verdict", "rejected")
    points = verdict_obj.get("total_penalty_points", 0)
    main_msg = verdict_obj.get("main_message", "")
    # failed_rules_summary now contains human-readable reason strings
    reasons = verdict_obj.get("failed_rules_summary", [])

    badge_class = {
        "approved": "verdict-approved",
        "manual_review": "verdict-review",
        "rejected": "verdict-rejected",
    }.get(verdict, "verdict-rejected")

    badge_text = {
        "approved": "ELIGIBLE",
        "manual_review": "UNDER REVIEW",
        "rejected": "NOT ELIGIBLE",
    }.get(verdict, "NOT ELIGIBLE")

    # Build human-readable reasons list — only for non-approved verdicts
    reasons_html = ""
    if verdict != "approved" and reasons:
        readable = [r for r in reasons if not r.startswith(("PL-", "EL-"))]
        if readable:
            items = "".join(f"<li>{r}</li>" for r in readable)
            reasons_html = f'<ul class="verdict-reasons">{items}</ul>'

    points_html = ""
    if verdict != "approved" and points > 0:
        points_html = (
            f'<div style="font-size:0.8rem; color:#6C757D; margin-top:0.5rem;">'
            f'Assessment score: {points} penalty point{"s" if points != 1 else ""}</div>'
        )

    st.markdown(
        f"""
        <div class="verdict-card">
            <span class="verdict-badge {badge_class}">{badge_text}</span>
            <div class="verdict-message">{main_msg}</div>
            {reasons_html}
            {points_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Rejection bubble (Tier 1 / hard reject)
# ─────────────────────────────────────────────────────────────────────────────

def render_rejection_bubble(message: str):
    """Show a styled rejection message from the bot."""
    st.markdown(
        f"""
        <div class="bot-row">
            <div class="bot-avatar">&#129302;</div>
            <div class="bot-bubble" style="border-left: 3px solid #DC3545;">
                {message}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
