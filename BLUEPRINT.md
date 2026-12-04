# CRD — System Blueprint

> [!IMPORTANT]
> **Local Demonstration Only:** This application is built strictly for local educational demonstration. It has **no login, no passwords, no sessions, no cookies, and no access control**. The "View as" switcher in the navigation bar is a UI demo-mode control, not a security boundary.

> [!NOTE]
> **Schema & Model Verification Note:** During blueprint drafting, `main.py` was inspected directly, while `credit_tracker_schema.sql`, `model_info.json`, `feature_columns.json`, and `cost_curve_data.csv` were not found at the workspace root (`c:\Users\hp\OneDrive\Documents\Desktop\PROJECT SCHOOL`). Table/column names below follow the project specification; exact SQL column types and `model_info.json` numeric defaults will be verified against those files before implementation.

---

## 1. Project Overview & Goals

**CRD** is a credit-card risk workbench powered by a pre-trained `scikit-learn` default-prediction model trained on the **UCI "Default of Credit Card Clients" (Taiwan, 2005)** dataset.

- **Primary User — Credit Analyst:** Searches a customer by ID or name, inspects ML risk probability, risk band, eligibility decision, counterfactual reason codes, strengths, behavioural metrics, bill-vs-payment trends, cost-sensitive recommendation, and a simulated Path-to-Eligibility plan. Records new monthly statements/payments, reviews/dismisses review flags, monitors the Rising-Risk Watchlist, and experiments with cost ratios in the Cost Lab.
- **Secondary View — Customer (Credit Health Journey):** Presents a supportive, jargon-free credit health view for a single customer ID (level, on-time streak, usage meter, badges, goals, plain-language reasons, and next step). **Never shows raw risk percentages.**
- **Admin View — Settings:** Edits all business rules stored in MySQL (`settings` table) and creates new fictional customers.

---

## 2. Fixed Tech Stack & Environment

| Component | Choice | Notes |
|---|---|---|
| **Python** | `C:\Users\hp\anaconda3\python.exe` (3.13.9) | `python` / `py` not on PATH; venv at `C:\venvs\credit-tracker` (outside OneDrive) |
| **Backend** | FastAPI + Uvicorn | Prefix `/api`, open endpoints, parameterised SQL only |
| **Database** | MySQL (`credit_tracker`) | SQLAlchemy + PyMySQL + `cryptography`; credentials in `.env` (never committed/printed) |
| **ML Model** | Pre-trained `scikit-learn` (`credit_default_model.joblib`) | Read-only; `add_features()` logic identical to prototype `main.py` |
| **Frontend** | Plain HTML, CSS, JavaScript (`fetch` API) | No React, no npm, no CDN links, no external fonts (system fonts only); works offline |
| **Testing** | `pytest` | Parity, unit, fairness, API integration, and config tests |
| **Theme** | `static/css/theme.css` | Light & dark mode, photo banners with gradient fallbacks, responsive from `375px` |

---

## 3. Folder Structure (One Purpose Per File, ~300 Lines Max)

```text
PROJECT SCHOOL/
├── app/
│   ├── main.py                 # FastAPI app factory, static mount, router registration
│   ├── config.py               # Loads .env DB URL & JSON configs (brand, views, journey)
│   ├── db.py                   # SQLAlchemy engine, session dependency (parameterised queries)
│   ├── models.py               # SQLAlchemy ORM models matching credit_tracker_schema.sql
│   ├── schemas.py              # Pydantic request/response schemas
│   ├── routers/
│   │   ├── customers.py        # Customer search, profile, create, statements, assess, history
│   │   ├── flags.py            # Flag listing & review/dismiss actions
│   │   ├── analytics.py        # Watchlist, portfolio summary, cost lab, advisor, journey
│   │   └── system.py           # Health, model-info, reason-codes, settings, config
│   └── services/
│       ├── scoring.py          # Model loading, add_features() (exact parity with main.py), risk_of()
│       ├── derive.py           # 6-month window builder + pay_status derivation rule
│       ├── eligibility.py      # Risk band, decision engine, suggested limit
│       ├── reasons.py          # R01-R04 counterfactuals, R05-R08 & S01-S04 rules (no demographics)
│       ├── flags.py            # F01-F07 review flag rules ("needs review" wording)
│       ├── watchlist.py        # 0-100 momentum score & Rising/Stable/Improving tiers
│       ├── advisor.py          # In-memory forward simulation (Path-to-Eligibility)
│       ├── cost.py             # Single-customer cost view & Cost Lab curve/strategies
│       └── journey.py          # Customer Credit Health Journey levels, streak, badges, goals
├── config/
│   ├── brand.json              # Project name, fictional bank brand name, tagline, SVG logo path
│   ├── views.json              # Views (Analyst, Customer, Admin) & navigation links per view
│   └── journey.json            # Credit Health Journey goals, usage targets, and badge definitions
├── db/
│   ├── schema.sql              # Reference copy / migration scripts if ever needed
│   └── seed.py                 # Seeds 60 fictional customers (1001-1060: 20 LOW, 20 MED, 20 HIGH)
├── data/
│   └── cost_curve_data.csv     # Validation & test probabilities + actual outcomes for Cost Lab
├── static/
│   ├── index.html              # Analyst Workbench
│   ├── customer.html           # Full Customer Profile, Statements, History & Flags
│   ├── watchlist.html          # Rising-Risk Watchlist
│   ├── flags.html              # Review Flags Queue
│   ├── cost.html               # Cost Lab
│   ├── journey.html            # Customer View: Credit Health Journey
│   ├── settings.html           # Admin View: Settings & Add Customer
│   ├── styleguide.html         # UI Component & Theme Reference
│   ├── css/
│   │   └── theme.css           # All colours, fonts, spacing, light/dark CSS variables
│   ├── js/                     # Small modular JS files (nav.js, api.js, charts.js, per-page JS)
│   └── assets/
│       ├── images/             # Optional banners + SVG bank logo & illustrated avatars
│       └── CREDITS.md          # Asset attribution
├── tests/                      # pytest suite
├── postman/                    # Postman collection for manual API checks
├── docs/                       # Viva & architecture notes
├── BLUEPRINT.md                # This file (single source of truth)
└── PROGRESS.md                 # Completed steps, files changed, how to run, test results
```

---

## 4. MySQL Data Model (`credit_tracker`)

All 6 tables live in the existing `credit_tracker` MySQL database (from `credit_tracker_schema.sql`).

### 4.1 Tables & Columns

1. **`customers`**
   - `id` (PK, starts at `1001`)
   - `full_name`, `email`, `phone`, `city` (fictional contact details)
   - `sex` (`1` = male, `2` = female), `education` (`1`–`4`), `marriage` (`1`–`3`), `age` (model inputs only; **never** used as reasons/flags)
   - `credit_limit` (NT$), `card_last4` (last 4 digits only; never full PAN or CVV), `avatar_key` (illustrated SVG avatar), `opened_on`, `status`
2. **`statements`**
   - `id` (PK), `customer_id` (FK -> `customers.id`), `statement_month` (DATE)
   - `bill_amount`, `amount_paid`, `pay_status` (`-2..9`)
   - Unique constraint on `(customer_id, statement_month)`
3. **`assessments`**
   - `id` (PK), `customer_id` (FK -> `customers.id`), `run_at` (DATETIME)
   - `risk_probability`, `risk_band` (`LOW`/`MEDIUM`/`HIGH`), `decision` (`ELIGIBLE`/`REVIEW`/`NOT ELIGIBLE`), `suggested_limit`
   - `snapshot` (JSON: model inputs, engineered features, reason codes, strengths)
4. **`reason_codes`**
   - `code` (PK), `kind` (`risk` or `strength`), `title`, `analyst_text`, `customer_text`, `sort_order`
   - Seeded codes:
     - **Risk (`R01`–`R08`):** `R01` Latest payment overdue, `R02` Repeated late payments, `R03` High credit usage, `R04` Low repayment compared with bills, `R05` Rising balance trend, `R06` Falling payments trend, `R07` Minimum-only payments, `R08` Over credit limit.
     - **Strength (`S01`–`S04`):** `S01` Latest payment on time, `S02` No late payments in 6 months, `S03` Low credit usage, `S04` Pays bills in full.
5. **`flags`**
   - `id` (PK), `customer_id` (FK -> `customers.id`), `statement_id` (nullable FK -> `statements.id`)
   - `flag_code` (`F01`–`F07`), `severity` (`low`/`medium`/`high`), `detail`, `status` (`open`/`reviewed`/`dismissed`)
   - `created_at`, `reviewed_by`, `reviewed_at`, `note`
6. **`settings`**
   - `setting_key` (PK), `setting_value` (JSON), `updated_at`, `updated_by`
   - Keys: `eligibility_policy`, `risk_bands`, `minimum_due_percent`, `cost_model`, `flag_rules`, `watchlist_weights`, `advisor_config`.

---

## 5. Core Business Rules & ML Pipeline

### 5.1 Model Inputs & `add_features()` Parity
- Query the customer's **6 most recent statements, newest first**:
  - `BILL_AMT1..6` = `bill_amount`, `PAY_AMT1..6` = `amount_paid`, `PAY_1..6` = `pay_status`.
  - `LIMIT_BAL` = `credit_limit`, plus `SEX`, `EDUCATION`, `MARRIAGE`, `AGE` from `customers`.
  - If fewer than 6 statements exist, return HTTP `400`/`422` with a clear `"Not enough history (requires at least 6 monthly statements)"` error.
- `services/scoring.py` preserves `add_features()` **identically** to `main.py` (`UTILIZATION`, `PAY_RATIO`, `AVG_DELAY`, `DELAY_TREND`, `MONTHS_LATE`, `AVG_BILL`).

### 5.2 Pay Status Derivation Rule (New Statements)
When an analyst records a new statement/payment (approximating the UCI dataset definition; seeded rows keep original dataset values):
1. If `bill_amount <= 0` -> `pay_status = -2` (no consumption / credit balance)
2. Else if `amount_paid >= bill_amount` -> `pay_status = -1` (paid in full)
3. Else if `amount_paid >= bill_amount * (minimum_due_percent / 100)` -> `pay_status = 0` (revolving / minimum paid)
4. Else -> `min(9, prev_status + 1)` if `prev_status > 0`, else `1` (months overdue).

### 5.3 Decision Engine (`settings.risk_bands` & `settings.eligibility_policy`)
- **Risk Band:** `HIGH` if `p >= threshold`; `MEDIUM` if `p >= low_cutoff`; else `LOW`.
- **Decision:**
  - `NOT ELIGIBLE` if `risk_band == "HIGH"` or `PAY_1 >= severe_pay_status`.
  - `ELIGIBLE` if `risk_band == "LOW"`, `MONTHS_LATE <= max_months_late`, and `UTILIZATION <= max_utilization`.
  - Otherwise `REVIEW`.
- **Suggested Limit:** `credit_limit * (1 + increase_percent / 100)` when `ELIGIBLE`; otherwise unchanged.
- *Disclaimer:* Eligibility policy is a demo assumption for an educational project.

### 5.4 Reason Codes & Fairness
- `R01`–`R04`: Counterfactual "what if this behaviour were healthy?" method from `main.py`, returning code, text, and `risk_drop_points`.
- `R05`–`R08` & `S01`–`S04`: Rule-based checks on the 6-month window.
- **Fairness Rule:** `SEX`, `EDUCATION`, `MARRIAGE`, and `AGE` are **never** surfaced as a reason, flag, or recommendation.
- Analysts see `analyst_text` + impact points; Customers see `customer_text`.

### 5.5 Review Flags (`F01`–`F07`, `settings.flag_rules`)
All flags use `"needs review"` wording (never `"fraud"` or `"criminal"`):
- `F01`: Payment far above the bill
- `F02`: Sudden bill spike
- `F03`: Over the credit limit
- `F04`: Maxed-out card with no payment for 2 months
- `F05`: Minimum-only payments for 4 months in a row
- `F06`: Payment recorded with no bill
- `F07`: Payment status jumps 3 or more levels
Generated on seed and on new statement creation. Reviewing/dismissing records `reviewed_by` (from header reviewer-name box), `reviewed_at`, and `note`.

### 5.6 Rising-Risk Watchlist (`settings.watchlist_weights`)
- Computes a `0–100` momentum score from 4 components, each scaled to `0–100` (`50` = neutral, `> 50` = worsening, `< 50` = improving):
  1. `status_worsening` (default `0.35`): latest `pay_status` minus average of earlier months.
  2. `usage_growth` (default `0.25`): recent 3-month average `bill / credit_limit` minus older 3-month average.
  3. `payment_decline` (default `0.25`): percentage drop in recent 3-month average `amount_paid` vs older 3-month average.
  4. `risk_change` (default `0.15`): when `>= 2` assessments exist, `latest_prob - previous_prob` in points (`50` when `< 2` assessments).
- Final score = clamped weighted average (`0..100`).
- **Tiers:** `Rising` (`score >= 60`), `Improving` (`score <= 40`), `Stable` (`40 < score < 60`).

### 5.7 Path-to-Eligibility Advisor (`settings.advisor_config`)
- **In-memory only** (never writes to MySQL).
- Simulates `1..horizon_months` future months by shifting the 6-month window and appending a hypothetical statement each month: `bill = min(avg_last_3_bills, usage_cap * credit_limit)`, `amount_paid = bill`, `pay_status = -1`.
- Reports earliest month the decision becomes `ELIGIBLE` (or `"not within the horizon"` with remaining blockers), plus an `"immediate step"` (paying outstanding dues now). Always labeled a **model-based estimate, not a guarantee**.

### 5.8 Cost-Sensitive Decisions & Cost Lab (`settings.cost_model`)
- `settings.cost_model` stores `fn` (missed defaulter cost), `fp` (false alarm cost), and `unit_value` (NT$ per cost unit), defaulting to `model_info.json`'s `cost_matrix`.
- **Single Customer:** `expected_cost_approve = p * fn`; `expected_cost_flag = (1 - p) * fp`; recommends the lower-cost action; `cost_threshold = fp / (fp + fn)`.
- **Portfolio Expected Cost:** Sum over customers of `latest_risk_probability * (latest_outstanding / unit_value) * unit_value` (reported in NT$ and cost units).
- **Cost Lab:** Reads `data/cost_curve_data.csv` (`validation_oof` and `test`), chooses `best_threshold` on `validation_oof` ONLY, computes `theory_threshold = 1 / (1 + fn/fp)`, strategy comparison on `test`, and precision-recall curve.
- *Disclaimer:* Cost ratio and unit values are demo assumptions.

### 5.9 Credit Health Journey (`config/journey.json`)
- **Levels:** `Rebuilding`, `Steady`, `Strong`, `Prime` derived from risk band + decision.
- **Metrics:** On-time streak (consecutive `pay_status <= 0` back from latest), credit usage meter vs goal, earned badges, goals, plain-language `"your next step"` from the advisor, and `customer_text` reasons. **No raw risk percentages.**

---

## 6. Pages & Stakeholder Views

Shared navigation bar on every page includes: **Brand/SVG Logo**, **View links** (driven by `config/views.json`), **"View as" switcher** (`Credit Analyst` / `Customer` / `Admin`), **Reviewer-name input** (default `"Credit Analyst"`, saved in `localStorage`), and **Light/Dark mode toggle**.

| Page | File | Purpose | Visible In View(s) |
|---|---|---|---|
| **Analyst Workbench** | `static/index.html` | Search customer, KPI tiles, short Rising-Risk Watchlist & open flags, full customer analysis, charts, advisor & cost view | Credit Analyst (default) |
| **Customer Details** | `static/customer.html` | Full customer profile, 6+ month statements table, record new statement/payment form, assessment history, customer flags | Credit Analyst |
| **Rising-Risk Watchlist** | `static/watchlist.html` | Full ranked momentum table (`Rising`, `Stable`, `Improving`) with score breakdown | Credit Analyst |
| **Review Flags Queue** | `static/flags.html` | Filterable list of flags (`open`/`reviewed`/`dismissed`, severity) with review/dismiss + note actions | Credit Analyst |
| **Cost Lab** | `static/cost.html` | Interactive `fn`/`fp` ratio sliders, threshold-vs-cost curve, strategy comparison table, precision-recall curve | Credit Analyst |
| **Credit Health Journey** | `static/journey.html` | Friendly customer view for one customer ID (level, streak, usage meter, badges, goals, next step, plain reasons) | Customer |
| **Admin Settings** | `static/settings.html` | Edit all 7 `settings` JSON policies/weights and add new fictional customers | Admin |
| **Style Guide** | `static/styleguide.html` | Design tokens, light/dark preview, buttons, badges, cards, responsive check (`375px+`) | All / Developer reference |

---

## 7. API Endpoints (Prefix `/api`, Open, No Auth)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check, DB connectivity, model status |
| `GET` | `/api/model-info` | Model type, threshold, test metrics, feature count |
| `GET` | `/api/reason-codes` | Full `reason_codes` catalogue (`R01`–`R08`, `S01`–`S04`) |
| `GET` | `/api/settings` | Fetch all 7 `settings` records |
| `PUT` | `/api/settings` | Update one or more `settings` records (`updated_by` from reviewer header/body) |
| `GET` | `/api/portfolio/summary` | KPI tiles: total customers, counts per risk band, open flags, rising-risk count, expected cost |
| `GET` | `/api/customers?q=` | Search customers by ID or name (or list all) |
| `POST` | `/api/customers` | Create a new fictional customer |
| `GET` | `/api/customers/{id}` | Customer profile, statements, latest assessment, flags |
| `POST` | `/api/customers/{id}/statements` | Record a new statement/payment, derive `pay_status`, run flags, re-assess |
| `POST` | `/api/customers/{id}/assess` | Run ML scoring, decision engine, reason codes, and save an `assessments` snapshot |
| `GET` | `/api/customers/{id}/assessments` | List historical assessments for a customer |
| `GET` | `/api/customers/{id}/advisor` | Run in-memory Path-to-Eligibility simulation (no DB writes) |
| `GET` | `/api/customers/{id}/cost-view` | Single-customer expected cost comparison & recommendation |
| `GET` | `/api/customers/{id}/flags` | List flags for one customer |
| `GET` | `/api/customers/{id}/journey` | Customer-friendly Credit Health Journey payload (no raw risk %) |
| `GET` | `/api/flags?status=&severity=` | List/filter all flags |
| `PATCH` | `/api/flags/{id}` | Mark flag `reviewed` or `dismissed` with `reviewed_by` and `note` |
| `GET` | `/api/watchlist` | Ranked Rising-Risk Watchlist across all customers |
| `GET` | `/api/cost/curve?fn=&fp=` | Cost Lab curve, optimal threshold, strategy comparison, PR curve from `cost_curve_data.csv` |

---

## 8. Test Plan (`pytest`)

1. **Model & Feature Parity (`tests/test_scoring.py`):**
   - Assert `services/scoring.py:add_features()` produces **exact** floating-point/integer parity with prototype `main.py:add_features()` across sample and edge-case rows.
   - Assert `< 6` statements raises a clear `"not enough history"` error.
2. **Pay Status & Decision Engine (`tests/test_rules.py`):**
   - Test all 4 branches of `derive_pay_status()` (`<=0`, paid in full, minimum due, overdue increment capped at `9`).
   - Test `ELIGIBLE`, `REVIEW`, and `NOT ELIGIBLE` transitions and `suggested_limit` calculation driven by `settings`.
3. **Reason Codes, Fairness & Wording (`tests/test_fairness_and_wording.py`):**
   - Verify `SEX`, `EDUCATION`, `MARRIAGE`, `AGE` never appear in reason codes, flags, or advisor output.
   - Verify flag texts never contain `"fraud"` or `"criminal"` and use `"needs review"`.
   - Verify `journey` payload contains no raw risk probability/percentage.
4. **Flags, Watchlist, Advisor & Cost (`tests/test_services.py`):**
   - Trigger each flag `F01`–`F07` and verify `PATCH /api/flags/{id}` stamps `reviewed_by`, `reviewed_at`, `note`.
   - Verify `watchlist` scores stay in `0..100` and assign `Rising`/`Stable`/`Improving`.
   - Verify `advisor` never mutates `assessments` or `statements` in MySQL.
   - Verify `cost` math (`p * fn` vs `(1 - p) * fp`, `fp / (fp + fn)`).
5. **API & Config Integration (`tests/test_api.py`):**
   - Smoke-test all `/api/*` endpoints via FastAPI `TestClient`, plus validate `config/brand.json`, `config/views.json`, and `config/journey.json` schemas.

