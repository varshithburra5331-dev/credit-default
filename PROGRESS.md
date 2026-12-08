# Project Progress

## Completed Prompts
- **Blueprint:** Created `BLUEPRINT.md` (approved).
- **Phase 1 (Skeleton & DB Connection):** Created folder structure, `main_prototype.py`, `requirements.txt` (`sqlalchemy>=2.0,<2.1`, `scikit-learn==1.9.1`), `requirements-dev.txt`, `.gitignore`, `.env.example`, `app/config.py`, `app/db.py`, `app/services/scoring.py`, `app/main.py`, and `tests/test_scoring_parity.py`.
- **Phase 2 / Prompt 3 (Seed & Schema Sync):** Copied `credit_tracker_schema.sql` -> `db/schema.sql`, created `app/models.py`, `db/seed.py`, `db/fix_names.py`, `tests/test_seed.py`.
- **Phase 3 / Prompt 4 (Core Customer & Assessment API):** Implemented `app/schemas.py`, `app/services/derive.py`, `app/services/eligibility.py`, `app/services/reasons.py`, `app/routers/customers.py`, `app/routers/system.py`, Postman collection/environment, `tests/test_api_core.py`.
- **Phase 4 (Design System & Analyst Workbench):** Built `config/brand.json`, `config/views.json`, `static/assets/images/brand-logo.svg`, `static/css/theme.css`, `static/js/api.js`, `static/js/components.js`, `static/js/nav.js`, `static/js/workbench.js`, `static/index.html`, and `GET /api/portfolio/summary`.
- **Phase 5 (Customer Details Page):** Built `static/customer.html` and `static/js/customer.js`.
- **Phase 6 (Statement & Payment Tracking):** Added `"Record Statement & Payment"` form, `pay_status_label`, `"Outstanding dues"` tiles, and `tests/test_statements_tracking.py`.
- **Phase 7 (Review Flags F01–F07):** Implemented `app/services/flags.py`, `app/routers/flags.py`, `db/recheck_flags.py`, `static/flags.html` + `static/js/flags.js`, and `tests/test_flags.py`.
- **Phase 8 (Rising-Risk Watchlist):** Implemented `app/services/watchlist.py`, `app/routers/analytics.py`, `static/watchlist.html` + `static/js/watchlist.js`, and `tests/test_watchlist.py`.
- **Phase 9 (Path-to-Eligibility Advisor):** Implemented in-memory `app/services/advisor.py`, `GET /api/customers/{id}/advisor`, and `tests/test_advisor.py`.
- **Phase 10 (Cost-Sensitive View & Cost Lab):** Implemented `app/services/cost.py`, `/api/cost/curve`, `static/cost.html`, and `tests/test_cost.py`.
- **Phase 11 (Credit Health Journey):** Created `config/journey.json`, `app/services/journey.py`, `GET /api/customers/{id}/journey`, `static/journey.html`, and `tests/test_journey.py`.
- **Phase 12 (Shared Nav, View Switcher & Admin Settings):** Added demo banner, `/api/settings` endpoints, `static/settings.html`, and `tests/test_settings.py`.
- **Phase 13 (UI Polish & Consistency):** Built `static/styleguide.html`, toasts, count-ups, shortcuts, and `@media print`.
- **Phase 14 (Quality Pass):** Expanded Postman collection, created `README.md`, added `tests/test_quality_pass.py`.
- **Phase 15 (Demo Readiness):** Completed `README.md`, `start.ps1`, `db/export_dump.py` -> `db/credit_tracker_full_dump.sql`.
- **Phase 16 (Viva & Presentation Docs):** Created `docs/ARCHITECTURE.md`, `docs/FILE_WALKTHROUGH.md`, `docs/DEMO_SCRIPT.md`, `docs/VIVA_QA.md`, and `docs/LIMITATIONS.md`.
- **Phase 17 (CRD Rename, Statement Validation, Test Isolation & Chart Legend):** Set `project_name` to `CRD`, added `/statements` validation, isolated tests in `credit_tracker_test`, simplified chart legend.
- **Phase 18 (USD/Base to INR Currency Conversion):** Centralized `1 USD = ₹93.13 INR` in `config/currency.json`, `app/services/currency.py`, and `static/js/currency.js` (`Intl.NumberFormat('en-IN')`); converted all monetary displays across backend text & all frontend pages while preserving layouts, non-currency metrics, and the production database (**36 passed** in `tools/verify_isolation.py`).
- **Phase 19 (Consecutive IDs & Edit/Delete for New Customers):** Enforced transactional `MAX(id)+1` ID allocation in `app/routers/customers.py` and `db/seed.py`; added `PUT`/`DELETE` endpoints for customers (`id > SEED_MAX_ID = 1060`, returning `403` for seeded `1001–1060`) and statements with `pay_status` recomputation and `< 6` statement handling; updated `static/js/customer.js` with conditional edit/delete controls and `tests/test_edit_delete.py`.

## Files Created / Changed (Latest)
- `app/schemas.py`, `app/routers/customers.py`, `db/seed.py`, `static/js/customer.js`, `tests/test_edit_delete.py`, `README.md`, `PROGRESS.md`

## How to Run (PowerShell)
```powershell
C:\venvs\credit-tracker\Scripts\Activate.ps1
python -m pytest -v
uvicorn app.main:app --reload
```

## Test Results
- `pytest -v`: running after `customer.html` / `customer.js` build.
- Chrome screenshots at `375px` and `1280px` remain unavailable until Chrome remote debugging (`chrome://inspect/#remote-debugging`) is enabled.

## Next Step
- Build statement recording, review flags (`F01`–`F07`), Rising-Risk Watchlist, Path-to-Eligibility advisor, Cost Lab, Credit Health Journey, and Admin Settings.
