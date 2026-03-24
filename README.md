# InCred Loan Eligibility Chatbot

A conversational loan eligibility assessment chatbot built for **InCred Finance** (Indian NBFC). The chatbot guides users through a structured questionnaire and evaluates their eligibility for **Personal Loans** and **Education Loans** using a deterministic, config-driven rules engine.

**Version 1** — Rule-based engine. All eligibility decisions are made by pure Python logic. Gemini API is used only for optional document field extraction (POI/POA, payslips, bank statements, etc.), never for eligibility decisions.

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
- [Document Upload & Extraction](#document-upload--extraction)
- [Edit Previous Answers](#edit-previous-answers)
- [UI Components](#ui-components)
- [Sidebar](#sidebar)
- [Session Logging & Reports](#session-logging--reports)
- [Customisation](#customisation)
- [Tech Stack](#tech-stack)
- [Version Roadmap](#version-roadmap)

---

## Features

- **Conversational chat UI** — Bot bubbles (left, with robot icon) and user answers (right, with user icon), built with Streamlit
- **Two loan products** — Personal Loan (PL) and Education Loan (EL), each with its own rules, questions, and config
- **68 eligibility rules** — 35 for Personal Loan, 33 for Education Loan, organised in three tiers
- **55 questions** — 30 for PL (with salaried/self-employed branching), 25 for EL (with student/co-applicant namespacing)
- **Config-driven thresholds** — Every threshold, limit, and penalty point lives in JSON config files; nothing hardcoded
- **Immediate Tier 1 rejection** — Hard knockout rules (age, income, CIBIL, NPA, ITR) end the conversation instantly with a styled NOT ELIGIBLE verdict card
- **Mid-batch rejection** — ITR, NPA, and institution recognition checks fire the moment the user answers, not at batch end
- **Penalty point scoring** — Tier 2 (borderline/fail) and Tier 3 (conjunctive risk) rules accumulate points; 0-2 = Approved, 3-5 = Manual Review, 6+ = Rejected
- **Conditional question routing** — Branch-aware (salaried vs self-employed), with skip logic for irrelevant questions
- **Batch-based progress** — 5 question batches with a visual progress bar and step labels
- **Derived calculations** — FOIR, proposed EMI, loan-to-income ratio, age at maturity, and more computed automatically between batches
- **Document upload via Gemini** — Upload POI/POA documents, payslips, bank statements, admission letters; Gemini extracts fields automatically and pre-fills answers with user confirmation
- **Edit previous answers** — Users can click "Edit" on any previous answer to roll back and re-enter it; all downstream answers, derived values, and rule results are recalculated
- **Address-based rules** — Residency stability scoring and cross-document name consistency checks
- **Verdict cards** — Styled result cards for all outcomes (Approved, Under Review, Not Eligible) with human-readable reasons
- **Sidebar** — Branding, Start Over, How It Works, session progress, document upload, V1/V2 toggle placeholder
- **Session logging** — Every conversation persisted to SQLite: questions, answers, derived calculations (with inputs), rule evaluations (with exact values checked), batch summaries, and final verdict
- **Markdown session reports** — Auto-generated per-session report showing the full audit trail: what was asked, what was answered, what was calculated, what each rule checked and why it passed/failed

---

## Architecture

Three-layer separation enforced by directory:

```
┌─────────────────────────────────────────────────────┐
│                    app.py (UI Layer)                 │
│  Streamlit page, session state, widget callbacks     │
│  Calls: controller + ui components                   │
└──────────────────────┬──────────────────────────────┘
                       │ FlowEvents
┌──────────────────────▼──────────────────────────────┐
│             controller/ (Orchestration)              │
│  question_bank.py — 55 question definitions          │
│  flow_controller.py — batch sequencing, routing      │
│  Calls: engine (never Streamlit)                     │
└──────────────────────┬──────────────────────────────┘
                       │ RuleResults
┌──────────────────────▼──────────────────────────────┐
│               engine/ (Pure Logic)                   │
│  calculators.py — 12 derived value functions         │
│  rules_engine.py — 68 rule functions + dispatch      │
│  Zero UI imports, zero side effects                  │
└─────────────────────────────────────────────────────┘
```

**Key design principles:**

1. **Engine has zero UI imports** — `engine/` is pure Python; it can be tested independently
2. **Controller never touches Streamlit** — Returns typed `FlowEvent` dicts that `app.py` translates into session state mutations
3. **Session state is the single source of truth** — All widget interactions use the Streamlit callback pattern
4. **Config-driven** — All thresholds live in `config/*.json`; changing a threshold never requires a code change
5. **V2-ready** — `gemini_verdict: None` placeholder in verdict objects; V2 adds a parallel Gemini call without modifying V1 logic

---

## Project Structure

```
Loan_Eligiiblity_Chatbot/
├── app.py                                 # Streamlit entry point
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
│   └── rules_engine.py                    # 68 rule functions + public API
├── controller/
│   ├── __init__.py
│   ├── question_bank.py                   # 55 question definitions (30 PL + 25 EL)
│   └── flow_controller.py                 # Batch sequencing, derived calcs, rule evaluation
├── services/
│   ├── __init__.py
│   ├── document_extractor.py              # Gemini API document extraction (POI/POA/income)
│   └── session_logger.py                  # SQLite logging + Markdown report generator
└── ui/
    ├── __init__.py
    ├── styles.css                          # Custom CSS (InCred branding, chat bubbles, edit buttons)
    ├── components.py                       # Input widget renderers (slider, currency, date, select, etc.)
    └── chat_renderer.py                    # Chat bubbles, progress bar, verdict card, edit buttons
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

# (Optional) Set up Gemini API for document upload
cp .env.example .env
# Edit .env and add: GEMINI_API_KEY=your_key
```

### Dependencies

| Package              | Version   | Purpose                              |
|----------------------|-----------|--------------------------------------|
| streamlit            | >= 1.35.0 | Web UI framework                     |
| google-generativeai  | >= 0.7.0  | Gemini API (document extraction)     |
| python-dotenv        | >= 1.0.0  | Environment variable management      |
| python-dateutil      | >= 2.9.0  | Date/age calculations                |
| Pillow               | >= 10.0.0 | Image processing for document upload |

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

Opens at `http://localhost:8501`.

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
| Tier 2 | **Scoring** — borderline or fail   | 1 (borderline) or 2 (fail) |
| Tier 3 | **Conjunctive risk** — multi-factor | 2 per trigger |

### Verdict Thresholds

| Total Penalty Points | Verdict          |
|----------------------|------------------|
| 0 – 2               | **Approved**     |
| 3 – 5               | **Manual Review** |
| 6+                   | **Rejected**     |

### Rule Counts

| Category                | PL  | EL  |
|-------------------------|-----|-----|
| Tier 1 (hard knockout)  | 12  | 11  |
| Tier 2 (scoring)        | 16  | 15  |
| Tier 3 (conjunctive)    | 7   | 7   |
| **Total**               | **35** | **33** |

Rules include standard lending checks (age, income, CIBIL, FOIR, employment tenure, active loans, EMI bounce history, credit card utilisation) plus address-based rules (residency stability, cross-document name consistency).

---

## Conversation Flow

```
greeting → loan_type_selection → opening (batch 0) → batch_1 → ... → batch_5 → verdict
                                                                                    ↓
                                    ← (Start Over) ← ended ←───────────────────── done
```

### Batch Progression

**Personal Loan (30 questions across 5 batches):**

| Batch | Label                 | Key Questions |
|-------|-----------------------|---------------|
| 0     | *(opening)*           | Loan amount, tenure, purpose |
| 1     | Personal details      | DOB, employment type, residency, address duration, dependants |
| 2     | Employment & income   | Salary/income (branched by employment type), employer category, consistency |
| 3     | Existing obligations  | Active loans, loan count, total EMI |
| 4     | Credit profile        | CIBIL, ITR, NPA, property ownership, credit history |
| 5     | Credit behaviour      | EMI bounce, credit enquiries, credit cards, utilisation |

**Education Loan (25 questions across 5 batches):**

| Batch | Label                 | Key Questions |
|-------|-----------------------|---------------|
| 0     | *(opening)*           | Loan amount |
| 1     | Student information   | DOB, admission offer, institution type, study destination (India/abroad) |
| 2     | Course details        | Course type, marks, duration, total fee |
| 3     | Co-applicant details  | Relationship, DOB, employment type, income, tenure, ITR, address, active loans, EMI, dependants |
| 4     | Collateral*           | Collateral offered, type |
| 5     | Credit profile        | CIBIL, NPA, EMI bounce |

*\*Batch 4 skipped if loan ≤ ₹1,50,00,000. When skipped, `collateral_offered` defaults to `False` and Tier 3 collateral rules (overseas + no collateral, large loan + no collateral, high FOIR + no collateral) still evaluate in Batch 5.*

### Special Handling

- **Mid-batch rejection** — ITR (PL-Q19), NPA (PL-Q20), institution (EL-Q04), co-applicant NPA (EL-Q22) fire immediately. When a mid-batch rejection occurs, all batch rules with available data are evaluated and logged (e.g. EL-T1-01 and EL-T1-02 appear as passed before EL-T1-03 fails), and a proper batch summary is created
- **PL-T3-05 hard reject** — Employment < 3 months ends conversation instantly
- **PL-T3-07 tenure suggestion** — Age > 52 + tenure > 36 months shows Yes/No suggestion to cap tenure
- **EL Batch 4 skip** — Collateral batch skipped when loan ≤ config threshold; T3 collateral rules still evaluate in Batch 5

---

## Question Bank

55 questions total (30 PL + 25 EL). Input types:

| Input Type       | Widget                                  | Submit Trigger |
|------------------|-----------------------------------------|----------------|
| `slider`         | Range slider with ₹ format for amounts  | Confirm button |
| `number_currency`| ₹ prefixed numeric input                | Confirm button |
| `date_picker`    | Date input (1940 – today)               | Confirm button |
| `single_select`  | Row of buttons (3–6 options)            | Immediate click |
| `dropdown`       | Selectbox for many options              | Confirm button |
| `yes_no`         | Two side-by-side Yes / No buttons       | Immediate click |

---

## Document Upload & Extraction

### Accepted Documents (per spec)

**Both loan types:** PAN card, Aadhaar card, Passport, Voter ID, Driving licence, Utility bill, Rental agreement, Payslip / Salary slip, Bank statement

**Education Loan additional:** Admission / Offer letter, Fee structure document, Marksheet

### How It Works

1. User uploads a document via the sidebar upload widget
2. **Single universal Gemini prompt** identifies the document type and extracts all relevant fields — no separate parsers per document type
3. Extracted fields are matched against unanswered questions
4. Bot shows confirmation: *"I found the following from your Aadhaar card: **Full name**: John Doe, **Dob**: 2002-04-11. Are these details correct?"*
5. On confirmation → values stored, corresponding questions auto-skipped
6. On rejection → values discarded, questions asked normally
7. Already-answered fields are silently ignored

### Field Mapping

| Extracted Field      | PL Data Key              | EL Data Key (namespace)         |
|----------------------|--------------------------|---------------------------------|
| full_name            | full_name                | full_name (co_applicant)        |
| date_of_birth        | dob                      | dob (co_applicant)              |
| net_monthly_salary   | net_monthly_salary       | net_monthly_income (co_applicant) |
| total_emi_debits     | total_existing_emi       | total_existing_emi (co_applicant) |
| institution_name     | —                        | institution_name (student)      |
| course_duration      | —                        | course_duration_months (student)|
| total_course_fee     | —                        | total_course_fee (student)      |

Uses **Gemini 2.5 Flash** with `temperature=0.0`. Requires `GEMINI_API_KEY` in `.env`.

---

## Edit Previous Answers

Users can edit any previously submitted answer during the conversation:

1. Each user answer displays a subtle **Edit** button
2. Clicking Edit **rolls back** the conversation to that question:
   - All answers from that point onward are removed from applicant data
   - All derived values (`_foir`, `_proposed_emi`, etc.) are cleared and will be recalculated
   - All rule results are cleared and will be re-evaluated
   - Chat history is truncated to just before that question
   - The question is re-presented for input
3. **Branch changes are safe** — if you edit employment type from "salaried" to "self-employed", all salaried-specific answers are removed and the self-employed branch is asked fresh

---

## UI Components

### Chat Bubbles
- Bot: Robot icon + light blue bubble (left-aligned)
- User: Dark blue bubble + user icon (right-aligned)
- Verdict: Styled card with coloured badge (green/yellow/red)

### Verdict Card
- **ELIGIBLE** (green badge) — approval message + next steps
- **UNDER REVIEW** (yellow badge) — review message
- **NOT ELIGIBLE** (red badge) — rejection message + human-readable reasons list + penalty point count
- Tier 1 rejections also render as NOT ELIGIBLE verdict cards (not plain bubbles)

### Progress Bar
Thin bar at top: "Step 2 of 5 — Employment & income". Only shown for batches 1–5.

---

## Sidebar

| Section | Content |
|---------|---------|
| Branding | InCred Finance logo + "Loan Eligibility Check" |
| Start Over | Resets entire conversation |
| Version Toggle | V1 Rule-based / V2 Gemini-assisted (V2 disabled, coming soon) |
| How It Works | Expandable one-paragraph explanation |
| Session Info | Current loan type + progress bar + step label |
| Document Upload | File uploader (PNG/JPG/PDF) with Gemini extraction |
| Footer | Version info |

---

## Session Logging & Reports

Every chatbot conversation is fully persisted to a local SQLite database (`data/sessions.db`) and an auto-generated Markdown report (`data/reports/{session_id}.md`). The `data/` directory is gitignored.

### Database Schema (5 tables)

| Table | Content | Key Fields |
|-------|---------|------------|
| `sessions` | One row per conversation | session_id, loan_type, verdict, total_penalty_points, timestamps |
| `question_answers` | Every Q&A | question_id, question_text, answer_value, answer_display, was_prefilled |
| `derived_calculations` | Every computed value | calc_name (foir, proposed_emi, etc.), inputs (JSON), result |
| `rule_evaluations` | Every rule check | rule_id, rule_name (human-readable), inputs_used (JSON with actual values checked), outcome, penalty_points, cumulative_points |
| `batch_summaries` | Per-batch rollup | batch_number, rules_evaluated, tier1_failure, points_this_batch, batch_outcome |

### Session Reports

A Markdown report is automatically generated when a session ends (verdict or abandon). Each report contains:

1. **Header** — Loan type, session ID, timestamps, final verdict, total penalty points
2. **Per-batch sections** with:
   - **Questions & Answers** table with source (Manual / Prefilled from document)
   - **Derivations** table — calculation name, exact input values, computed result
   - **Rules Evaluated** table — rule ID, human-readable description of what the rule checks, the exact applicant values that were evaluated, outcome (✅ Pass / ⚠️ Borderline / ❌ Fail / ⏭️ Skipped), penalty points
   - **Batch Result** — continued / rejected / verdict reached
3. **Verdict Summary** — penalty points breakdown, list of passed rules, list of skipped rules

Example rule evaluation row in a report:

| Rule ID | Rule Name | What Was Checked | Outcome | Points |
|---|---|---|---|---|
| PL-T2-04 | Employment tenure >= 6 months at current employer | current_employer_tenure=3_6_months | ⚠️ Borderline | +1 |
| PL-T1-03 | Salaried income >= ₹20,000/month | net_monthly_salary=60000, threshold=20000 | ✅ Pass | 0 |

### Querying the Database

```bash
# Open with any SQLite viewer, or via Python:
python -c "
import sqlite3
con = sqlite3.connect('data/sessions.db')
for row in con.execute('SELECT session_id, loan_type, final_verdict, total_penalty_points FROM sessions'):
    print(row)
"
```

### Session ID in UI

The active session ID is shown in the sidebar (first 8 characters). On the verdict screen, the full report file path is displayed.

### Resilience

- **WAL mode** — SQLite uses Write-Ahead Logging to prevent lock contention during rapid Streamlit reruns
- **Retry on critical writes** — `complete_session()` retries once with a 200ms pause if the first attempt fails
- **Orphan cleanup** — On app startup, any sessions without a verdict from previous runs are automatically marked `abandoned` and their reports generated
- **Verdict persistence safety net** — When clicking "Start a new check", the app extracts the verdict from session state and writes it to the DB as a fallback in case the original `complete_session` call failed
- **Skipped batch logging** — Batches skipped by condition (e.g. EL batch 4 collateral) are logged with `batch_outcome=skipped` and appear in reports with an explanation
- **Tier 1 failure isolation** — When a Tier 1 rule fails, remaining T2/T3 rules in the same batch are marked `skipped` (not evaluated), preventing misleading penalty point accumulation in reports

---

## Customisation

### Adding a New Rule

1. Add threshold to `config/personal_loan_rules.json` or `education_loan_rules.json`
2. Write rule function in `engine/rules_engine.py` following `_check_XX_YY_ZZ(data, config)` pattern
3. Add to `RULE_DISPATCH` dict
4. Add to appropriate batch in `PL_BATCH_RULES` or `EL_BATCH_RULES` in `flow_controller.py`
5. If rule needs new data, add question in `question_bank.py`
6. Add rejection/reason message to `messages.json`

### Changing a Threshold

Edit the value in the JSON config file. No code changes needed.

---

## Tech Stack

| Component         | Technology                          |
|-------------------|-------------------------------------|
| Language          | Python 3.11+                        |
| Web Framework     | Streamlit                           |
| Rules Engine      | Pure Python (no ML/AI dependencies) |
| Document AI       | Google Gemini 2.5 Flash (optional)  |
| Date Handling     | python-dateutil                     |
| Config Format     | JSON                                |
| Styling           | Custom CSS                          |

---

## Version Roadmap

| Version | Status | Description |
|---------|--------|-------------|
| **V1** | **Current** | Rule-based eligibility engine. Deterministic verdict from 68 rules. Gemini used only for document extraction. |
| **V2** | Planned | LLM-assisted eligibility. After all data is collected, Gemini also evaluates eligibility holistically. Both verdicts (rule-based + LLM) shown side by side. |
| **Dashboard** | Planned | Comparison dashboard for loan officers showing V1 vs V2 verdicts across applications, building confidence in the LLM approach. |

---

*Version 1.1 — Rule-based eligibility engine with session logging, report generation, address rules, and DB resilience improvements. All verdicts are indicative only and subject to final document verification.*
