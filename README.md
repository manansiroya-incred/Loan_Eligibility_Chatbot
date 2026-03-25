# InCred Loan Eligibility Chatbot

A conversational loan eligibility assessment chatbot built for **InCred Finance** (Indian NBFC). The chatbot guides users through a structured questionnaire and evaluates their eligibility for **Personal Loans** and **Education Loans** using a deterministic, config-driven rules engine — with an optional parallel assessment from Google Gemini.

**Version 2** — Dual-verdict system. V1 rule-based engine produces a deterministic verdict from 71 rules. V2 adds a parallel Gemini LLM assessment that evaluates the applicant holistically, shown side-by-side with V1 on the verdict screen. A comparison dashboard tracks agreement rates and highlights where human-like reasoning diverges from mechanical rule matching.

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the App](#running-the-app)
- [Loan Products](#loan-products)
- [Rules Engine](#rules-engine)
- [Conversation Flow](#conversation-flow)
- [Question Bank](#question-bank)
- [V2 Gemini Verdict](#v2-gemini-verdict)
- [Comparison Dashboard](#comparison-dashboard)
- [Document Upload & Extraction](#document-upload--extraction)
- [Edit Previous Answers](#edit-previous-answers)
- [Session Logging & Reports](#session-logging--reports)
- [UI Components](#ui-components)
- [Customisation](#customisation)
- [Tech Stack](#tech-stack)

---

## Features

### Core

- **Two loan products** — Personal Loan (PL) and Education Loan (EL), each with its own rules, questions, and config
- **71 eligibility rules** — 37 for Personal Loan, 34 for Education Loan, organised in three tiers
- **61 questions** — 33 for PL (with salaried/self-employed branching), 28 for EL (with student/co-applicant namespacing)
- **Config-driven thresholds** — Every threshold, limit, and penalty point lives in JSON config files; nothing hardcoded
- **Conversational chat UI** — Bot bubbles (left) and user answers (right) with icons, built with Streamlit

### V1 Rules Engine

- **Immediate Tier 1 rejection** — Hard knockout rules (age, income, CIBIL, NPA, ITR) end the conversation instantly
- **Mid-batch rejection** — ITR, NPA, and institution recognition checks fire the moment the user answers, not at batch end
- **Penalty point scoring** — Tier 2 (borderline/fail) and Tier 3 (conjunctive risk) rules accumulate points; 0-2 = Approved, 3-5 = Manual Review, 6+ = Rejected
- **Negative points** — EL-T2-16 (placement guarantee / scholarship) can award -1 points, clamped at `max(0, total)` before verdict
- **Contextual data questions** — Loan composition risk (PL), recent overdue history (PL), post-degree employment context (EL) feed V1 scoring rules
- **Derived calculations** — FOIR, proposed EMI, loan-to-income ratio, age at maturity, and more computed automatically between batches

### V2 Gemini Assessment

- **Parallel LLM verdict** — After all questions are answered, Gemini evaluates the applicant holistically as a "senior credit analyst at an Indian NBFC"
- **Side-by-side comparison** — V1 (left panel) and V2 (right panel) shown together with agreement/disagreement indicator
- **Confidence levels** — Gemini returns High/Medium/Low confidence; low confidence signals genuine ambiguity
- **Disagreement analysis** — When V1 and V2 differ, the verdict screen shows what V1 penalised that Gemini considers acceptable and vice versa
- **Recommended actions** — Confidence-calibrated lookup table maps V1/V2/confidence combinations to specific officer actions (Proceed, Flag, Escalate, etc.)
- **"Why was I rejected?" improvement plan** — For rejected/manual_review applicants, a second Gemini call generates personalised improvement suggestions with timelines

### Dashboard & Analytics

- **Session comparison dashboard** — Separate Streamlit page showing all V2 sessions with filters, metrics, and detail views
- **Agreement rate over time** — Line chart tracking V1/V2 convergence across sessions
- **Rule disagreement heatmap** — Which rules most frequently cause V1 to differ from V2
- **Per-session detail view** — Applicant snapshot, derivations, V1 rules breakdown, V2 assessment, side-by-side comparison table

### Document & Session Management

- **Document upload via Gemini** — Upload POI/POA documents, payslips, bank statements; Gemini extracts fields and pre-fills answers
- **Edit previous answers** — Click Edit on any answer to roll back; all downstream data recalculated
- **Session logging** — Every conversation persisted to SQLite with full audit trail
- **Markdown session reports** — Auto-generated reports showing every question, derivation, rule check, and verdict

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    app.py (UI Layer)                 │
│  Streamlit page, session state, widget callbacks     │
│  Calls: controller + ui components                   │
└──────────────────────┬──────────────────────────────┘
                       │ FlowEvents
┌──────────────────────▼──────────────────────────────┐
│             controller/ (Orchestration)              │
│  question_bank.py — 61 question definitions          │
│  flow_controller.py — batch sequencing, routing      │
│  Calls: engine + services (never Streamlit)          │
└──────────────────────┬──────────────────────────────┘
                       │ RuleResults
┌──────────────────────▼──────────────────────────────┐
│               engine/ (Pure Logic)                   │
│  calculators.py — 12 derived value functions         │
│  rules_engine.py — 71 rule functions + dispatch      │
│  Zero UI imports, zero side effects                  │
└─────────────────────────────────────────────────────┘
┌─────────────────────────────────────────────────────┐
│               services/ (External I/O)               │
│  document_extractor.py — Gemini document extraction  │
│  gemini_verdict.py — V2 LLM verdict + improvement    │
│  session_logger.py — SQLite + Markdown reports       │
└─────────────────────────────────────────────────────┘
```

**Key design principles:**

1. **Engine has zero UI imports** — `engine/` is pure Python; it can be tested independently
2. **Controller never touches Streamlit** — Returns typed `FlowEvent` dicts that `app.py` translates into session state mutations
3. **V1 is never modified by V2** — V2 is a purely additive layer; V1 verdict is always computed first and shown regardless
4. **Config-driven** — All thresholds live in `config/*.json`; changing a threshold never requires a code change

---

## Project Structure

```
Loan_Eligiiblity_Chatbot/
├── app.py                                 # Streamlit entry point (chatbot)
├── requirements.txt                       # Python dependencies
├── .env.example                           # Gemini API key template
├── .gitignore
├── config/
│   ├── personal_loan_rules.json           # PL thresholds & limits
│   ├── education_loan_rules.json          # EL thresholds & limits
│   └── messages.json                      # All user-facing messages & rejection reasons
├── engine/
│   ├── __init__.py
│   ├── calculators.py                     # 12 pure calculation functions
│   └── rules_engine.py                    # 71 rule functions + public API
├── controller/
│   ├── __init__.py
│   ├── question_bank.py                   # 61 question definitions (33 PL + 28 EL)
│   └── flow_controller.py                 # Batch sequencing, derived calcs, rule evaluation
├── services/
│   ├── __init__.py
│   ├── document_extractor.py              # Gemini document field extraction (POI/POA/income)
│   ├── gemini_verdict.py                  # V2 Gemini verdict service + improvement plan
│   └── session_logger.py                  # SQLite logging + Markdown report generator
├── ui/
│   ├── __init__.py
│   ├── styles.css                          # Custom CSS (branding, chat bubbles, V2 panels)
│   ├── components.py                       # Input renderers (slider, currency, date, select, multi-select)
│   └── chat_renderer.py                    # Chat bubbles, progress bar, V1/V2 verdict cards
├── pages/
│   └── dashboard.py                        # V1 vs V2 comparison dashboard
└── data/                                   # (gitignored) SQLite DB + session reports
    ├── sessions.db
    └── reports/*.md
```

---

## Installation

```bash
# Clone the repository
git clone <repository-url>
cd Loan_Eligiiblity_Chatbot

# Create virtual environment
python -m venv venv
source venv/bin/activate        # Linux/macOS
venv\Scripts\activate           # Windows

# Install dependencies
pip install -r requirements.txt

# Set up Gemini API key (required for V2 verdict + document upload)
cp .env.example .env
# Edit .env and add: GEMINI_API_KEY=your_key
```

### Dependencies

| Package              | Version   | Purpose                                  |
|----------------------|-----------|------------------------------------------|
| streamlit            | >= 1.35.0 | Web UI framework                         |
| google-generativeai  | >= 0.7.0  | Gemini API (V2 verdict + doc extraction) |
| python-dotenv        | >= 1.0.0  | Environment variable management          |
| python-dateutil      | >= 2.9.0  | Date/age calculations                    |
| Pillow               | >= 10.0.0 | Image processing for document upload     |

---

## Configuration

All eligibility thresholds are in JSON config files — no code changes needed to adjust them:

- **`config/personal_loan_rules.json`** — PL product limits, Tier 1/2/3 thresholds, penalty points
- **`config/education_loan_rules.json`** — EL product limits, moratorium settings, Tier 1/2/3 thresholds
- **`config/messages.json`** — All user-facing messages, tier 1 rejection messages (keyed by rule ID), tier 2/3 rejection reasons in plain language

---

## Running the App

```bash
streamlit run app.py
```

Opens at `http://localhost:8501`. The comparison dashboard is accessible from the sidebar navigation.

---

## Loan Products

| Parameter           | Personal Loan             | Education Loan              |
|---------------------|---------------------------|-----------------------------|
| Loan Amount         | ₹50,000 – ₹40,00,000     | ₹50,000 – ₹2,00,00,000     |
| Tenure              | 12 – 60 months (user)     | Derived from course + grace |
| Interest Rate       | 14% p.a. (assumed)        | 11% p.a. (assumed)          |
| Collateral          | Not required              | Required above ₹1.5 crore  |
| Co-applicant        | Not required              | Mandatory                   |
| Grace Period        | N/A                       | 12 months after course      |

---

## Rules Engine

### Rule Tiers

| Tier   | Behaviour                          | Points on Failure |
|--------|------------------------------------|-------------------|
| Tier 1 | **Hard knockout** — immediate rejection | 0 (instant reject) |
| Tier 2 | **Scoring** — borderline or fail   | -1 to +2 |
| Tier 3 | **Conjunctive risk** — multi-factor | 2 per trigger |

### Verdict Thresholds

| Total Penalty Points | Verdict          |
|----------------------|------------------|
| 0 – 2               | **Approved**     |
| 3 – 5               | **Manual Review** |
| 6+                   | **Rejected**     |

Penalty points are clamped at `max(0, total)` — negative points (EL-T2-16 placement guarantee) reduce penalties from other rules but cannot push below zero.

### Rule Counts

| Category                | PL  | EL  |
|-------------------------|-----|-----|
| Tier 1 (hard knockout)  | 12  | 11  |
| Tier 2 (scoring)        | 18  | 16  |
| Tier 3 (conjunctive)    | 7   | 7   |
| **Total**               | **37** | **34** |

Rules include: age, income, CIBIL, FOIR, employment tenure, active loans, EMI bounce history, credit card utilisation, address stability, loan composition risk, recent overdue history, post-degree employment support, and cross-document consistency.

---

## Conversation Flow

```
greeting → loan_type_selection → opening (batch 0) → batch_1 → ... → batch_5 → verdict
                                                                          ↓ (V2 active)
                                                                    Gemini assessment
                                                                          ↓
                                                                    side-by-side verdict
```

### Batch Progression

**Personal Loan (33 questions across 5 batches):**

| Batch | Label                 | Key Questions |
|-------|-----------------------|---------------|
| 0     | *(opening)*           | Loan amount, tenure, purpose |
| 1     | Personal details      | DOB, employment type, residency, address duration, dependants |
| 2     | Employment & income   | Salary/income (branched), employer category, consistency, SE income nature |
| 3     | Existing obligations  | Active loans, loan count, total EMI, loan composition types |
| 4     | Credit profile        | CIBIL, recent overdue history, ITR, NPA, property, credit history |
| 5     | Credit behaviour      | EMI bounce, credit enquiries, credit cards, utilisation |

**Education Loan (28 questions across 5 batches):**

| Batch | Label                 | Key Questions |
|-------|-----------------------|---------------|
| 0     | *(opening)*           | Loan amount |
| 1     | Student information   | DOB, admission offer, institution type, study destination |
| 2     | Course details        | Course type, marks, duration, fee, post-degree support |
| 3     | Co-applicant details  | Relationship, DOB, employment, income, tenure, ITR, address, loans, dependants, assets, fee funding |
| 4     | Collateral*           | Collateral offered, type |
| 5     | Credit profile        | CIBIL, NPA, EMI bounce |

*\*Batch 4 skipped if loan ≤ ₹1,50,00,000. When skipped, `collateral_offered` defaults to `False` and Tier 3 collateral rules still evaluate in Batch 5.*

---

## Question Bank

61 questions total (33 PL + 28 EL). Input types:

| Input Type       | Widget                                  | Submit Trigger |
|------------------|-----------------------------------------|----------------|
| `slider`         | Range slider with ₹ format for amounts  | Confirm button |
| `number_currency`| ₹ prefixed numeric input                | Confirm button |
| `date_picker`    | Date input (1940 – today)               | Confirm button |
| `single_select`  | Row of buttons (3–6 options)            | Immediate click |
| `multi_select`   | Checkboxes with Confirm button          | Confirm button |
| `dropdown`       | Selectbox for many options              | Confirm button |
| `yes_no`         | Two side-by-side Yes / No buttons       | Immediate click |

---

## V2 Gemini Verdict

When the V2 toggle is enabled in the sidebar, an additional Gemini API call is made after all questions are answered. This produces a parallel assessment alongside the V1 rule-based verdict.

### How It Works

1. User enables V2 toggle before starting a session
2. Conversation proceeds identically to V1 — same questions, same batches
3. After the last batch, V1 verdict is computed by the rules engine
4. A structured prompt is sent to Gemini with 5 sections: context, applicant summary, derived calculations, V1 verdict details, and instructions
5. Gemini returns a structured JSON verdict with reasoning, strengths, concerns, and disagreement analysis
6. Both verdicts are displayed side-by-side on the verdict screen

### Gemini Response Schema

```json
{
    "verdict": "approved | manual_review | rejected",
    "confidence": "high | medium | low",
    "reasoning": "Plain language explanation",
    "key_strengths": ["positive factors"],
    "key_concerns": ["risk factors"],
    "agreement_with_rules_engine": true | false,
    "disagreement_explanation": "Why Gemini disagrees (if applicable)",
    "factors_rules_engine_missed": ["contextual factors V1 cannot capture"],
    "factors_rules_engine_overcounted": ["penalties Gemini considers too harsh"]
}
```

### Verdict Screen Layout (V2 Active)

```
┌─────────────────────────────────────────────────┐
│  ✅ Both assessments agree / ⚠️ Differ           │
├──────────────────────┬──────────────────────────┤
│  V1 RULE-BASED       │  V2 GEMINI ASSESSMENT    │
│  Badge + message     │  Badge + confidence      │
│  Reasons list        │  Reasoning paragraph     │
│  Points total        │  Strengths (green)       │
│                      │  Concerns (amber)        │
├──────────────────────┴──────────────────────────┤
│  DISAGREEMENT DETAILS (only when they differ)   │
└─────────────────────────────────────────────────┘
```

### "Why Was I Rejected?" Improvement Plan

When the verdict is rejected or manual_review with V2 active, a second Gemini call generates a personalised improvement plan showing what to change, what's needed, specific suggestions, and estimated timelines for each area.

### Error Handling

- If the Gemini API is unavailable, V1 verdict is shown alone with a note
- Malformed JSON responses are caught and fall back gracefully
- Version is locked at session start — toggling mid-session has no effect

---

## Comparison Dashboard

Accessible from the sidebar navigation (`pages/dashboard.py`). Reads from the SQLite database.

### Summary Metrics

Four cards: Total sessions, V1/V2 agreement rate, most common disagreement pattern, average penalty points for approved sessions.

### Trend Charts

- **Agreement rate over time** — line chart showing V1/V2 convergence
- **Rule disagreement heatmap** — which rules most frequently cause V1 to differ from V2

### Session Table

Filterable by loan type, verdict, agreement status. Each row shows: session ID, loan type, date, V1 verdict + points, V2 verdict + confidence, agreement icon, recommended action.

### Recommended Actions

Confidence-calibrated lookup table:

| V1 | V2 | V2 Confidence | Action |
|---|---|---|---|
| Approved | Approved | High | Proceed — strong agreement |
| Approved | Manual review | High | Flag for review — Gemini concern |
| Rejected | Approved | High | Escalate — major disagreement |
| Manual review | Approved | High | Consider approving — Gemini overrides |

### Session Detail View

Expandable per-session view with 5 sections: applicant snapshot, derivations, V1 rules breakdown, V2 Gemini assessment, side-by-side comparison.

---

## Document Upload & Extraction

### Accepted Documents

**Both loan types:** PAN card, Aadhaar card, Passport, Voter ID, Driving licence, Utility bill, Rental agreement, Payslip / Salary slip, Bank statement

**Education Loan additional:** Admission / Offer letter, Fee structure document, Marksheet

### How It Works

1. User uploads a document via the sidebar widget
2. **Single universal Gemini prompt** identifies the document type and extracts all relevant fields
3. Extracted fields are matched against unanswered questions
4. Bot shows confirmation with extracted values
5. On confirmation → values stored, corresponding questions auto-skipped
6. On rejection → values discarded, questions asked normally

Uses **Gemini 2.5 Flash** with `temperature=0.0`. Requires `GEMINI_API_KEY` in `.env`.

---

## Edit Previous Answers

1. Each user answer displays a subtle **Edit** button
2. Clicking Edit **rolls back** the conversation to that question — all downstream answers, derived values, and rule results are cleared and recalculated
3. **Branch changes are safe** — editing employment type from salaried to self-employed removes all salaried-specific answers

---

## Session Logging & Reports

Every conversation is persisted to `data/sessions.db` (SQLite) and `data/reports/{session_id}.md` (Markdown).

### Database Schema

| Table | Content |
|-------|---------|
| `sessions` | One row per conversation — verdict, points, timestamps, gemini_verdict JSON |
| `question_answers` | Every Q&A with source (manual/prefilled) |
| `derived_calculations` | Every computed value with inputs JSON and result |
| `rule_evaluations` | Every rule check with inputs, outcome, penalty points, cumulative total |
| `batch_summaries` | Per-batch rollup with outcome (continued/rejected/verdict_reached/skipped) |

### Session Reports

Auto-generated Markdown with: header, per-batch Q&A + derivations + rules + batch result, verdict summary with penalty breakdown, and V2 Gemini assessment section (when V2 active).

### Resilience

- **WAL mode** — SQLite Write-Ahead Logging prevents lock contention
- **Retry on critical writes** — `complete_session()` retries once on failure
- **Orphan cleanup** — Abandoned sessions detected and marked at startup
- **Verdict persistence safety net** — Verdict extracted from session state as fallback on DB failure
- **Tier 1 failure isolation** — T2/T3 rules skipped (not evaluated) after T1 failure in same batch

---

## UI Components

### Chat Bubbles
- Bot: Robot icon + light blue bubble (left-aligned)
- User: Dark blue bubble + user icon (right-aligned)

### Verdict Cards
- **ELIGIBLE** (green badge) — approval message
- **UNDER REVIEW** (yellow badge) — review message
- **NOT ELIGIBLE** (red badge) — rejection message + human-readable reasons + penalty points
- V2 active: two-panel layout with agreement indicator and disagreement details

### Sidebar
| Section | Content |
|---------|---------|
| Branding | InCred Finance + "Loan Eligibility Check" |
| Start Over | Resets entire conversation |
| V1/V2 Toggle | Switch between rule-only and Gemini-assisted mode |
| Session Info | Loan type + progress bar + V2 mode indicator |
| Document Upload | File uploader with Gemini extraction |

---

## Customisation

### Adding a New Rule

1. Add threshold to `config/personal_loan_rules.json` or `education_loan_rules.json`
2. Write rule function in `engine/rules_engine.py` following `_check_XX_YY_ZZ(data, config)` pattern
3. Add to `RULE_DISPATCH` dict
4. Add to appropriate batch in `PL_BATCH_RULES` or `EL_BATCH_RULES` in `flow_controller.py`
5. Add description in `RULE_DESCRIPTIONS` and inputs mapping in `_build_rule_inputs`
6. If rule needs new data, add question in `question_bank.py`
7. Add rejection/reason message to `messages.json`

### Changing a Threshold

Edit the value in the JSON config file. No code changes needed.

---

## Tech Stack

| Component         | Technology                          |
|-------------------|-------------------------------------|
| Language          | Python 3.11+                        |
| Web Framework     | Streamlit (multipage)               |
| Rules Engine      | Pure Python (no ML/AI dependencies) |
| LLM Assessment    | Google Gemini 2.5 Flash             |
| Document AI       | Google Gemini 2.5 Flash             |
| Database          | SQLite (WAL mode)                   |
| Date Handling     | python-dateutil                     |
| Config Format     | JSON                                |
| Styling           | Custom CSS                          |

---

*Version 2.0 — Dual-verdict eligibility engine (rule-based + Gemini LLM). 71 rules, 61 questions, session logging, comparison dashboard. All verdicts are indicative only and subject to final document verification.*
