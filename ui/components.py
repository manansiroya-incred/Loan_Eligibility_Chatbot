"""
Streamlit UI components — each function renders a specific input type.

Every render function uses the Streamlit callback pattern:
    - Widget value is written to session_state via on_change / on_click callbacks.
    - Return values of widgets are NEVER used in conditional logic.
    - This prevents duplicate chat messages on Streamlit reruns.

All components live inside the input panel at the bottom of the page.
"""

import streamlit as st
from datetime import date, timedelta


# ─────────────────────────────────────────────────────────────────────────────
# Callback helpers
# ─────────────────────────────────────────────────────────────────────────────

def _submit_answer(value):
    """Store the submitted answer in session state for app.py to pick up."""
    st.session_state["pending_answer"] = value
    st.session_state["answer_submitted"] = True


def _submit_from_widget(widget_key: str):
    """Callback for widgets that write to st.session_state[widget_key]."""
    val = st.session_state.get(widget_key)
    if val is not None:
        _submit_answer(val)


# ─────────────────────────────────────────────────────────────────────────────
# Shared formatting
# ─────────────────────────────────────────────────────────────────────────────

def format_currency(amount) -> str:
    """Format a number as Indian currency: ₹12,34,567."""
    if amount is None:
        return ""
    amount = int(amount)
    if amount < 0:
        return f"-₹{format_currency(-amount)[1:]}"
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


def format_user_answer(question: dict, value) -> str:
    """Return a human-readable string for the user's answer (shown in user bubble)."""
    itype = question["input_type"]

    if itype == "yes_no":
        return "Yes" if value is True else "No"

    if itype == "multi_select":
        options = question.get("options", [])
        label_map = {opt["value"]: opt["label"] for opt in options}
        if isinstance(value, list):
            labels = [label_map.get(v, v) for v in value]
            return ", ".join(labels) if labels else "None selected"
        return str(value)

    if itype in ("single_select", "dropdown"):
        options = question.get("options", [])
        for opt in options:
            if opt["value"] == value:
                return opt["label"]
        return str(value)

    if itype == "number_currency":
        return format_currency(value)

    if itype == "slider":
        if question.get("data_key") in ("loan_amount",):
            return format_currency(value)
        if question.get("unit_suffix"):
            return f"{value} {question['unit_suffix']}"
        return str(value)

    if itype == "date_picker":
        if isinstance(value, date):
            return value.strftime("%d %b %Y")
        return str(value)

    return str(value)


# ─────────────────────────────────────────────────────────────────────────────
# Input renderers — called inside the input panel container
# ─────────────────────────────────────────────────────────────────────────────

def render_slider(question: dict):
    """Render a slider with a submit button."""
    q = question
    wk = f"widget_{q['id']}"

    col1, col2 = st.columns([4, 1])
    with col1:
        if q.get("data_key") == "loan_amount":
            st.slider(
                "Amount",
                min_value=q.get("slider_min", 0),
                max_value=q.get("slider_max", 100),
                value=q.get("slider_default", q.get("slider_min", 0)),
                step=q.get("slider_step", 1),
                format="₹%d",
                key=wk,
                label_visibility="collapsed",
            )
        else:
            label = q.get("unit_suffix") or "Value"
            st.slider(
                label,
                min_value=q.get("slider_min", 0),
                max_value=q.get("slider_max", 100),
                value=q.get("slider_default", q.get("slider_min", 0)),
                step=q.get("slider_step", 1),
                key=wk,
                label_visibility="collapsed",
            )
    with col2:
        st.button("Submit", key=f"btn_{q['id']}", on_click=_submit_from_widget, args=(wk,))


def render_number_currency(question: dict):
    """Render a numeric input prefixed with ₹ and a submit button."""
    q = question
    wk = f"widget_{q['id']}"

    suffix = q.get("unit_suffix", "")
    if suffix:
        st.caption(f"₹ amount ({suffix})")

    col1, col2 = st.columns([4, 1])
    with col1:
        st.number_input(
            "Amount (₹)",
            min_value=0,
            step=1000,
            value=0,
            key=wk,
            label_visibility="collapsed",
        )
    with col2:
        st.button("Submit", key=f"btn_{q['id']}", on_click=_submit_from_widget, args=(wk,))


def render_date_picker(question: dict):
    """Render a date picker with a submit button."""
    q = question
    wk = f"widget_{q['id']}"

    col1, col2 = st.columns([4, 1])
    with col1:
        st.date_input(
            "Date",
            value=date.today() - timedelta(days=365 * 25),
            min_value=date(1940, 1, 1),
            max_value=date.today(),
            key=wk,
            label_visibility="collapsed",
        )
    with col2:
        st.button(
            "Submit",
            key=f"btn_{q['id']}",
            on_click=lambda: _submit_answer(
                st.session_state.get(wk).isoformat()
                if st.session_state.get(wk)
                else None
            ),
        )


def render_single_select(question: dict):
    """Render a row of buttons — clicking one submits the answer immediately."""
    q = question
    options = q.get("options", [])
    cols = st.columns(min(len(options), 4))
    for idx, opt in enumerate(options):
        with cols[idx % len(cols)]:
            st.button(
                opt["label"],
                key=f"sel_{q['id']}_{opt['value']}",
                on_click=_submit_answer,
                args=(opt["value"],),
                use_container_width=True,
            )


def render_multi_select(question: dict):
    """Render checkboxes for multi-select. Submit button sends list of selected values."""
    q = question
    options = q.get("options", [])

    # Use two columns for checkboxes
    cols = st.columns(2)
    for idx, opt in enumerate(options):
        with cols[idx % 2]:
            st.checkbox(
                opt["label"],
                key=f"ms_{q['id']}_{opt['value']}",
                value=False,
            )

    def _on_multi_submit():
        selected = []
        for opt in options:
            if st.session_state.get(f"ms_{q['id']}_{opt['value']}", False):
                selected.append(opt["value"])
        _submit_answer(selected if selected else [])

    st.button(
        "Confirm selection",
        key=f"ms_btn_{q['id']}",
        on_click=_on_multi_submit,
        use_container_width=True,
    )


def render_dropdown(question: dict):
    """Render a selectbox with a submit button."""
    q = question
    wk = f"widget_{q['id']}"
    options = q.get("options", [])
    labels = [opt["label"] for opt in options]

    col1, col2 = st.columns([4, 1])
    with col1:
        st.selectbox(
            "Select",
            options=labels,
            key=wk,
            label_visibility="collapsed",
        )
    with col2:
        def _on_dropdown_submit():
            selected_label = st.session_state.get(wk)
            for opt in options:
                if opt["label"] == selected_label:
                    _submit_answer(opt["value"])
                    return

        st.button("Submit", key=f"btn_{q['id']}", on_click=_on_dropdown_submit)


def render_yes_no(question: dict):
    """Render Yes and No buttons side by side."""
    q = question
    col1, col2, _ = st.columns([1, 1, 2])
    with col1:
        st.button(
            "Yes",
            key=f"yes_{q['id']}",
            on_click=_submit_answer,
            args=(True,),
            use_container_width=True,
        )
    with col2:
        st.button(
            "No",
            key=f"no_{q['id']}",
            on_click=_submit_answer,
            args=(False,),
            use_container_width=True,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Tenure suggestion panel
# ─────────────────────────────────────────────────────────────────────────────

def render_tenure_suggestion(message: str, suggested: int, current: int):
    """
    Render the PL-T3-07 tenure suggestion with two action buttons.
    """
    st.markdown(
        f'<div class="tenure-suggestion-card"><p>{message}</p></div>',
        unsafe_allow_html=True,
    )
    col1, col2, _ = st.columns([2, 2, 3])
    with col1:
        st.button(
            f"Yes, reduce to {suggested} months",
            key="tenure_yes",
            on_click=_submit_answer,
            args=(suggested,),
            use_container_width=True,
        )
    with col2:
        st.button(
            f"No, keep {current} months",
            key="tenure_no",
            on_click=_submit_answer,
            args=(current,),
            use_container_width=True,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Loan type selection cards
# ─────────────────────────────────────────────────────────────────────────────

def render_loan_type_cards():
    """Render the full-screen loan type selection with two large cards."""
    col1, col2 = st.columns(2)
    with col1:
        with st.container():
            st.markdown(
                '<div style="text-align:center; font-size:2.5rem; margin-bottom:0.5rem;">💼</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div style="text-align:center; font-weight:600; font-size:1.15rem; '
                'color:#1B3A6B; margin-bottom:0.3rem;">Personal Loan</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div style="text-align:center; font-size:0.85rem; color:#6C757D;">'
                '₹50,000 – ₹40,00,000</div>',
                unsafe_allow_html=True,
            )
            st.button(
                "Check eligibility",
                key="card_personal_loan",
                on_click=_submit_answer,
                args=("personal_loan",),
                use_container_width=True,
            )
    with col2:
        with st.container():
            st.markdown(
                '<div style="text-align:center; font-size:2.5rem; margin-bottom:0.5rem;">🎓</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div style="text-align:center; font-weight:600; font-size:1.15rem; '
                'color:#1B3A6B; margin-bottom:0.3rem;">Education Loan</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div style="text-align:center; font-size:0.85rem; color:#6C757D;">'
                '₹50,000 – ₹50,00,000</div>',
                unsafe_allow_html=True,
            )
            st.button(
                "Check eligibility",
                key="card_education_loan",
                on_click=_submit_answer,
                args=("education_loan",),
                use_container_width=True,
            )


# ─────────────────────────────────────────────────────────────────────────────
# Main dispatcher
# ─────────────────────────────────────────────────────────────────────────────

_RENDERERS = {
    "slider": render_slider,
    "number_currency": render_number_currency,
    "date_picker": render_date_picker,
    "single_select": render_single_select,
    "multi_select": render_multi_select,
    "dropdown": render_dropdown,
    "yes_no": render_yes_no,
}


def render_input(question: dict):
    """
    Render the appropriate input widget for a question.
    Called from app.py inside the input panel area.
    """
    renderer = _RENDERERS.get(question["input_type"])
    if renderer:
        renderer(question)
    else:
        st.warning(f"Unknown input type: {question['input_type']}")
