# File-by-File Walkthrough (In Execution Order)

## 1. Startup & Configuration
- **`.env` / `.env.example`:** Holds MySQL host, port, user, password, and database name (`credit_tracker`). `.env` is ignored by Git so secrets are never committed.
- **`app/config.py`:** Uses `python-dotenv` to read `.env` and builds the SQLAlchemy connection URL (`mysql+pymysql://...`).
- **`app/db.py`:** Creates the SQLAlchemy `engine` and `SessionLocal`, plus `check_db_connection()` (`SELECT 1`) for `/api/health` and `start.ps1`.
- **`app/models.py`:** Defines Python classes (`Customer`, `Statement`, `Assessment`, `ReasonCode`, `Flag`, `Setting`) mapped to the 6 MySQL tables via SQLAlchemy ORM.
- **`app/main.py`:** Starts FastAPI, registers the 4 API routers (`/api/*`), and mounts `/config` and `/static` (serving `index.html` at `/`).

## 2. Core Scoring & Request Flow
- **`app/services/derive.py`:**
  - *Concept — Deriving Model Inputs:* Takes the 6 newest monthly statements (`statement_month DESC`) and maps them to `BILL_AMT1..6`, `PAY_AMT1..6`, `PAY_1..6`, plus `LIMIT_BAL` and demographics (`23` raw inputs).
  - *Concept — Pay Status Rule:* Approximates the UCI status (`-2` no bill, `-1` paid in full, `0` minimum paid, `1..9` months late) when a new statement is recorded.
- **`app/services/scoring.py`:**
  - *Concept — Feature Engineering Parity:* Loads `credit_default_model.joblib` and runs `add_features()` (identical to `main_prototype.py`) to compute `UTILIZATION`, `PAY_RATIO`, `AVG_DELAY`, `DELAY_TREND`, `MONTHS_LATE`, and `AVG_BILL` before calling `predict_proba()`.
- **`app/services/eligibility.py`:**
  - *Concept — Settings-Driven Policy:* Reads `risk_bands` and `eligibility_policy` from the MySQL `settings` table to assign `LOW`/`MEDIUM`/`HIGH` and `ELIGIBLE`/`REVIEW`/`NOT ELIGIBLE` (blocked customers never get a limit increase).
- **`app/services/reasons.py`:**
  - *Concept — Counterfactual Reason Codes:* Tests `"what if this behaviour group were healthy?"` (`R01`–`R04`) to measure risk drop in percentage points, adds rule-based `R05`–`R08` and strengths `S01`–`S04`, and pulls human text from `reason_codes`. Never uses `sex`, `education`, `marriage`, or `age`.

## 3. Operational & Analytical Services
- **`app/services/flags.py`:** Evaluates `F01`–`F07` `"needs review"` signals using thresholds in `settings.flag_rules` whenever a statement is recorded or `python -m db.recheck_flags` runs.
- **`app/services/watchlist.py`:** Computes a `0–100` momentum score from 4 weighted components (`settings.watchlist_weights`) and assigns `Rising`, `Stable`, or `Improving`.
- **`app/services/advisor.py`:** Runs an **in-memory forward simulation** (`1..horizon_months`) by shifting the 6-month window with hypothetical capped, paid-in-full statements—never writes to MySQL.
- **`app/services/cost.py`:** Computes single-customer expected cost (`p * fn` vs `(1 - p) * fp`) and Cost Lab curves from `data/cost_curve_data.csv` (picking the best threshold on `validation_oof` only).
- **`app/services/journey.py`:** Translates risk band, decision, streak, and advisor output into encouraging customer levels, SVG badges (`config/journey.json`), and plain tips without raw risk percentages.

## 4. API Routers (`app/routers/`)
- **`system.py`:** `/api/health`, `/api/model-info`, `/api/reason-codes`, `/api/portfolio/summary`, `/api/settings` (`GET`, `PUT`, `POST /reset`).
- **`customers.py`:** `/api/customers` search/create, `/statements`, `/assess`, `/assessments`, `/flags`.
- **`flags.py`:** `/api/flags` queue and `PATCH /api/flags/{id}` review/dismiss.
- **`analytics.py`:** `/api/watchlist`, `/api/customers/{id}/advisor`, `/api/customers/{id}/cost-view`, `/api/cost/curve`, `/api/customers/{id}/journey`.

## 5. Offline Frontend (`static/` & `config/`)
- **`config/brand.json` & `config/views.json`:** Drive the bank logo/name and the `"View as"` switcher links in `static/js/nav.js`.
- **`static/css/theme.css`:** Single source of truth for light/dark colors, spacing, typography, banner overlays, and `@media print`.
- **`static/js/api.js` & `static/js/components.js`:** `fetch()` wrapper, safe `el()` DOM builder (escapes all text), deterministic SVG avatars, semicircular gauge, and SVG charts.
- **Pages:** `index.html` (`workbench.js`), `customer.html` (`customer.js`), `watchlist.html` (`watchlist.js`), `flags.html` (`flags.js`), `cost.html` (`cost.js`), `journey.html` (`journey.js`), `settings.html` (`settings.js`), `styleguide.html`.
