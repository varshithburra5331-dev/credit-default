# Viva Questions & Answers (40 Likely Questions)

### Dataset, Model & Metrics
1. **What dataset was the model trained on?**  
   The UCI *"Default of Credit Card Clients"* dataset (Taiwan, 2005), with 30,000 credit-card clients and 6 months of billing/payment history.
2. **What kind of model is used?**  
   A pre-trained `scikit-learn` (`1.9.1`) soft-voting ensemble combining tuned `HistGradientBoostingClassifier` and `RandomForestClassifier`.
3. **What are the model's test metrics?**  
   From `model_info.json`: ROC-AUC `0.7781`, accuracy `0.7839`, precision `0.5108`, recall `0.5535`, and F1 `0.5313` at threshold `0.29`.
4. **Why is ROC-AUC ~0.78 acceptable here?**  
   Credit default prediction has noisy human behaviour; 0.78 ROC-AUC is typical for the UCI Taiwan 2005 benchmark without external bureau data.
5. **Why did we pin `scikit-learn==1.9.1`?**  
   `joblib` serializes internal tree/estimator structures; loading with a different `sklearn` version can break unpickling or alter predictions.
6. **What does `predict_proba()` return?**  
   Two probabilities `[P(no default), P(default)]`; we take column `1` (`[0, 1]`) as `risk_probability`.

### Feature Engineering & Multicollinearity
7. **What are the 6 engineered features in `add_features()`?**  
   `UTILIZATION`, `PAY_RATIO`, `AVG_DELAY`, `DELAY_TREND`, `MONTHS_LATE`, and `AVG_BILL`.
8. **Why is `PAY_RATIO` defined as `total_paid / (total_bill + 1)` clipped at `5`?**  
   Adding `+ 1` prevents division by zero when total bills are `0`, and clipping at `5` stops tiny bills with large payments from creating extreme outliers.
9. **Why must `add_features()` stay identical to the notebook?**  
   Any change in formula or column order (`feature_columns.json`) causes train-serving skew and invalidates model probabilities.
10. **What is multicollinearity, and how does your model handle it?**  
    `BILL_AMT1..6` and `AVG_BILL` are correlated; tree ensembles (`HistGradientBoosting` + `RandomForest`) handle collinear features naturally without matrix inversion instability.

### Validation, Thresholds & Cost Matrix
11. **How is the F1 threshold (`0.29`) different from `0.50`?**  
    Because defaults are the minority class (~22%), `0.29` maximizes F1 on validation out-of-fold predictions rather than assuming a symmetric `0.50` cutoff.
12. **What is the cost matrix in `model_info.json` and `settings.cost_model`?**  
    Missing a defaulter (`FN`) costs `5` units; a false alarm (`FP`) costs `1` unit (`5:1` ratio), with `unit_value = NT$ 1,000` in MySQL settings.
13. **What is the theoretical cost-optimal threshold formula?**  
    `fp / (fp + fn)` = `1 / (1 + fn/fp)`. At `5:1`, theory gives `1/6 = 0.1667`.
14. **Why is the Cost Lab's best threshold chosen on `validation_oof` only?**  
    Choosing the threshold on the `test` split would leak test labels into hyperparameter selection; picking on `validation_oof` (`0.15` at `5:1`) keeps `test` evaluation unbiased.
15. **How does the per-customer cost recommendation work?**  
    It compares `p * fn` (expected cost to approve) against `(1 - p) * fp` (expected cost to flag/review) and recommends the cheaper action.

### Risk Bands, Eligibility & Pay Status
16. **How are risk bands assigned?**  
    `HIGH` if `p >= 0.29`, `MEDIUM` if `p >= 0.174`, else `LOW` (read dynamically from `settings.risk_bands`).
17. **What are the eligibility rules?**  
    `NOT ELIGIBLE` if `HIGH` or `PAY_1 >= 2`; `ELIGIBLE` if `LOW`, `MONTHS_LATE <= 0`, and `UTILIZATION <= 0.80`; otherwise `REVIEW`. Blocked customers never receive a limit increase.
18. **How is `pay_status` derived for new statements?**  
    `bill <= 0` -> `-2`; `paid >= bill` -> `-1`; `paid >= minimum_due` -> `0`; else `prev_status + 1` (if `> 0`) or `1`, capped at `9`.

### Reason Codes, Flags, Watchlist & Advisor
19. **How do counterfactual reason codes (`R01`–`R04`) work?**  
    We replace one behaviour group (`latest_status`, `earlier_status`, `bills`, `repayments`) with a healthy baseline, re-score, and measure how many percentage points the risk drops.
20. **What are `R05`–`R08` and `S01`–`S04`?**  
    Rule-based risk drivers (rising balance, falling payments, minimum-only, over limit) and strengths (on time, no lates, low usage, pays in full) stored in `reason_codes`.
21. **Why do flags say "needs review" instead of "fraud"?**  
    Unusual behaviour (like an overpayment or bill spike) can have benign explanations; flagging is an operational cue, never a legal accusation.
22. **How do you prevent duplicate flags?**  
    `flags` has a unique key `(customer_id, statement_id, flag_code)` and `evaluate_flags_for_customer()` checks existing codes before inserting.
23. **How does the Rising-Risk Watchlist score (`0–100`) work?**  
    It combines 4 weighted components (`status_worsening`, `usage_growth`, `payment_decline`, `risk_change`) from `settings.watchlist_weights` into `Rising` (`>=60`), `Stable`, or `Improving` (`<=40`).
24. **Does the Path-to-Eligibility Advisor write to MySQL?**  
    Never. It shifts an in-memory 6-month window with hypothetical paid-in-full statements (`bill <= 30%` of limit) and labels results as model-based estimates.

### MySQL, API, Frontend & Postman
25. **Why MySQL instead of SQLite or CSV?**  
    MySQL provides strict `CHECK` constraints, `ENUM` types, `UNIQUE` keys, `JSON` columns, and multi-table foreign-key integrity (`db/schema.sql`).
26. **Why does `customers.id` start at `1001`?**  
    `AUTO_INCREMENT=1001` in `db/schema.sql` gives realistic 4-digit account IDs for search demos.
27. **How does the frontend talk to FastAPI without React or npm?**  
    Plain ES modules using the browser's built-in `fetch()` API (`static/js/api.js`) and safe DOM creation (`textContent`).
28. **How do you prevent SQL injection?**  
    All queries use SQLAlchemy ORM / bound parameters—never string concatenation. Tested with `' OR 1=1 --`.
29. **How do you prevent XSS in the UI?**  
    `components.js` builds elements with `document.createTextNode` / `textContent` and never passes raw API data into `innerHTML`.
30. **Why is the `settings` table JSON-driven?**  
    So admins can tune policies, thresholds, flag rules, and weights in `settings.html` without editing Python code.
31. **What is the Postman collection used for?**  
    `postman/credit_tracker.postman_collection.json` tests all 21 `/api/*` endpoints automatically via Collection Runner.

### No-Login Design, Fairness & Security Hygiene
32. **Why does this app have no login or passwords?**  
    By design, it is a local educational demonstration. The `"View as"` switcher (`config/views.json`) lets an examiner preview all 3 stakeholder views immediately.
33. **How would you add authentication in production?**  
    Add a `users` table with `bcrypt`/`argon2` password hashes, issue short-lived `HttpOnly` signed JWT/session cookies, and enforce role-based dependencies (`Depends(require_role("analyst"))`) on `/api/*` routers.
34. **How do you enforce fairness?**  
    `SEX`, `EDUCATION`, `MARRIAGE`, and `AGE` are model inputs only—never shown as reason codes, flags, advisor blockers, or journey tips (verified by automated regex tests).
35. **How do you protect customer privacy?**  
    All 60 customers are fictional, only `card_last4` is stored (never full PAN or CVV), and avatars are deterministic SVGs.
36. **Where are database credentials stored?**  
    In `.env` (listed in `.gitignore`), never hardcoded or printed.

### Limitations & Engineering Choices
37. **Why is the virtual environment at `C:\venvs\credit-tracker`?**  
    The workspace is inside OneDrive; keeping thousands of `venv` files outside OneDrive prevents sync lag and file-locking errors.
38. **Why is there no CDN or external font?**  
    Using system fonts and inline/local SVGs guarantees the app works 100% offline during a viva.
39. **What happens if a customer has fewer than 6 statements?**  
    `derive.py` raises a clear `422` `"Not enough history"` error instead of guessing missing months.
40. **Could this app be used for real bank lending?**  
    No—see `docs/LIMITATIONS.md`: it uses 2005 Taiwan data, assumed demo policies/costs, and has no authentication.
