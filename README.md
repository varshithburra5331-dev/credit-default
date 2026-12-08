# CRD — Credit Card Risk Workbench

> **Local Demonstration Only:** This application is built strictly for local educational demonstration. There is **no login, no passwords, no sessions, no cookies, and no access control**. The **"View as"** switcher (`Credit Analyst`, `Customer`, `Admin`) in the navigation bar is a demo-mode control, not security.

## 1. What This Project Is
**CRD** is a full-stack credit-card risk workbench powered by a pre-trained `scikit-learn` ensemble (`credit_default_model.joblib`) trained on the **UCI "Default of Credit Card Clients" (Taiwan, 2005)** dataset. It includes:
- Live ML risk scoring with counterfactual reason codes (`R01`–`R08`, `S01`–`S04`)
- Monthly statement & payment tracking (`pay_status` derivation + outstanding dues)
- Operational `"needs review"` flags (`F01`–`F07`)
- Rising-Risk Watchlist (`0–100` momentum score)
- In-memory Path-to-Eligibility Advisor (model-based estimate)
- Cost-Sensitive Decision View & Cost Lab (`validation_oof` threshold optimization)
- Customer-facing Credit Health Journey (no raw risk percentages)
- Dynamic MySQL-backed Admin Settings

## 2. Requirements
- **OS:** Windows (PowerShell), macOS, or Linux
- **Python:** Python 3.10+
- **Database:** MySQL 8.0.16+ (for `CHECK` constraints and `JSON` columns)
- **Offline Frontend:** Plain HTML/CSS/JS (`fetch` API, system fonts only — no React, npm, or CDNs)

## 3. Setup From Zero (PowerShell)
Open PowerShell in the project folder:

```powershell
# 1. Create a virtual environment (keep outside cloud-synced folders if desired)
python -m venv .venv

# 2. Activate it and install dependencies
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt

# 3. Create .env from .env.example and fill in your MySQL credentials
Copy-Item .env.example .env

# 4. Create the MySQL database & import the portable dump (or schema + seed)
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS credit_tracker CHARACTER SET utf8mb4;"
Get-Content db\credit_tracker_full_dump.sql -Raw | mysql -u root -p credit_tracker

# (Or to seed from the raw .xls dataset instead of the dump:)
# Get-Content db\schema.sql -Raw | mysql -u root -p credit_tracker
# python -m db.seed
# python -m db.recheck_flags

# 5. Run the test suite (uses an isolated credit_tracker_test database)
pytest -v

# 6. Start the server
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000/` in your browser.

## 4. Pages & "View as" Switcher
The **"View as"** dropdown in the top navigation bar switches between three stakeholder views (defined in `config/views.json`):
- **Credit Analyst (default):**
  - `static/index.html` — Analyst Workbench (search, KPIs, risk gauge, reason codes, 6-month chart)
  - `static/customer.html?id=1001` — Full Customer Profile, Statements, Record Form, Flags, Advisor, Cost View
  - `static/watchlist.html` — Rising-Risk Watchlist
  - `static/flags.html` — Review Flags Queue
  - `static/cost.html` — Cost Lab
- **Customer:**
  - `static/journey.html` — Credit Health Journey (levels, streak, usage meter, SVG badges, goals, plain-language next step)
- **Admin:**
  - `static/settings.html` — Edit all 7 MySQL settings & add fictional customers
  - `static/styleguide.html` — Design system & component reference

## 5. Folder Structure
- `app/` — FastAPI app (`main.py`, `config.py`, `db.py`, `models.py`, `schemas.py`, `routers/`, `services/`)
- `config/` — `brand.json`, `views.json`, `journey.json`
- `db/` — `schema.sql`, `seed.py`, `fix_names.py`, `recheck_flags.py`, `export_dump.py`, `credit_tracker_full_dump.sql`
- `data/` — `cost_curve_data.csv`
- `static/` — HTML pages, `css/theme.css`, `js/`, `assets/`
- `tests/` — `pytest` suite
- `postman/` — Postman collection & environment (`21` endpoints)

## 6. Postman Collection Runner
1. Import `postman/credit_tracker.postman_collection.json` and `postman/credit_tracker.postman_environment.json`.
2. Select the **Credit Tracker Local** environment (`base_url = http://127.0.0.1:8000`).
3. Click **Run** in **Collection Runner** to execute all 21 API requests and automated assertions.

## 7. API Endpoints
- **Customers & Statements (`app/routers/customers.py`):**
  - `GET /api/customers` — Search/list customers
  - `POST /api/customers` — Create a customer with consecutive `MAX(id)+1` ID allocation
  - `GET /api/customers/{id}` — Full customer profile + statements + flags
  - `PUT /api/customers/{id}` — Update customer profile (`id > 1060` only; seeded `1001–1060` return `403`)
  - `DELETE /api/customers/{id}` — Delete customer and cascade statements, assessments, and flags (`204`; seeded `1001–1060` return `403`)
  - `POST /api/customers/{id}/statements` — Record a monthly statement & payment and refresh risk/flags
  - `PUT /api/customers/{id}/statements/{statement_id}` — Update statement amounts/month (`id > 1060` only), recompute `pay_status`, and refresh risk/flags
  - `DELETE /api/customers/{id}/statements/{statement_id}` — Delete statement (`id > 1060` only), recompute later `pay_status`, and refresh risk/flags (gracefully handles `< 6` remaining statements)
  - `GET /api/customers/{id}/assessments` — Assessment history
  - `POST /api/customers/{id}/assess` — Run a fresh ML risk assessment
  - `GET /api/customers/{id}/advisor` — Path-to-Eligibility Advisor
  - `GET /api/customers/{id}/journey` — Customer Credit Health Journey
- **Analytics, Flags & System:**
  - `GET /api/portfolio/summary`, `GET /api/watchlist`, `GET /api/cost/curve`, `POST /api/cost/simulate`
  - `GET /api/flags`, `PATCH /api/flags/{flag_id}`
  - `GET /api/health`, `GET /api/model/info`, `GET /api/reason-codes`, `GET /api/settings`, `PUT /api/settings/{key}`
