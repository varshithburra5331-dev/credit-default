# Project notes: what we built, step by step, and why

**One-line summary:** a credit-card risk workbench. A Credit Analyst searches a customer, the app reads that customer's 6 monthly statements from MySQL, rebuilds the model inputs, runs a trained machine-learning model and shows risk, an eligibility decision, reasons, a cost view, an advisor plan, a watchlist and review flags. A Customer view shows a friendly "Credit Health Journey". There is no login (demo mode, local use only).

---

## 1. Data and problem
- **Dataset:** UCI "Default of Credit Card Clients" (Taiwan, 2005): 30,000 clients, 23 inputs, target = default next month (yes/no).
- **Why classification:** two possible answers, and past answers are known (supervised learning).
- **Why accuracy is not enough:** only about 22% of clients default, so "nobody defaults" would be about 78% accurate and useless. We use ROC-AUC, PR-AUC, recall, F1 and cost.
- **Honest ceiling:** the columns do not contain enough information for a perfect model. Every serious approach we tried landed at ROC-AUC 0.76-0.78. A near-perfect score would signal data leakage.

## 2. Notebook (credit_default_notebook.ipynb) and the reason for each step
| Step | What | Why |
|---|---|---|
| 1 Problem definition | Binary classification, supervised | Defines the goal and the metrics |
| 2 Data collection | Load the Excel file (header row 2) | The real column names are in the second row |
| 3 Preprocessing | Rename `PAY_0` to `PAY_1`, drop `ID`, merge undocumented education/marriage codes, remove 35 duplicates | Clean, consistent inputs without deleting useful rows |
| 4 EDA | Class balance, default rate by payment status, education, limit; correlations | Understand patterns before modelling; `PAY_1` is the strongest signal |
| 4B Multicollinearity | Heatmap, scatter plots, VIF | The six bill columns are almost copies (correlation up to 0.95, VIF 14-26). Trees tolerate this; we summarise them in `AVG_BILL` |
| 5 Feature engineering | Utilization, payment ratio, average delay, delay trend, months late, average bill | Behaviour matters more than raw numbers (for example 50,000 on a 55,000 limit) |
| 6 Model selection | Logistic Regression, Decision Tree, Random Forest, Gradient Boosting, SVM; `class_weight='balanced'`; scaling in a pipeline | Compare fairly on the same split; balance helps the rare class |
| 7 Training | Fit all, compare ROC-AUC, PR-AUC, F1 | Gradient Boosting (0.777) and Random Forest (0.771) lead |
| 8 Evaluation | Confusion matrix, ROC and PR curves, permutation importance | `MONTHS_LATE` (our own feature) is the most important |
| 9A Tuning | RandomizedSearchCV, 3-fold cross-validation | Better settings without touching the test set |
| 9B Ensemble | Soft voting of tuned Gradient Boosting and Random Forest | Different models make different mistakes; averaging steadies the result |
| 9C Threshold | Chosen on out-of-fold training predictions (F1): 0.29 | The default 0.5 misses defaulters; choosing on validation data avoids cheating |
| 9D Innovation | Risk bands (LOW / MEDIUM / HIGH) and an eligibility engine | Turns a probability into a decision; real default rates rise about 10% / 21% / 51% across the bands |
| 9E Cost-sensitive | Cost matrix FN:FP = 5:1, cost-optimal threshold 0.15 (theory 0.167), about 50% cheaper than approving everyone | A missed defaulter costs more than a false alarm; the best threshold falls as the ratio rises |
| 10 Saving | joblib model, feature list, model info, cost curve data | The web app loads files instead of retraining |

**Why two thresholds:** 0.29 (F1) defines the risk bands; 0.15 (cost) answers "is it worth extending credit?".

## 3. Architecture
Browser (HTML, CSS, JavaScript with `fetch`) -> FastAPI backend -> MySQL, and the backend loads the saved model.
- **Why a backend at all:** a browser cannot talk to MySQL, cannot load a scikit-learn model, and must never hold database passwords. `fetch` is only the messenger.
- **Why FastAPI:** fast to write, automatic input validation, and a free test page at `/docs`.
- **Why plain JavaScript, no npm or CDN:** simple to explain, works offline.

## 4. Database (MySQL, 6 tables)
- `customers`, `statements` (one row per month), `assessments` (every model run is saved, so risk history exists), `reason_codes` (an editable catalogue), `flags` ("needs review" signals), `settings` (all editable rules as JSON).
- **Why settings in the database:** an admin can change rules without touching code, which is the "flexible app" requirement.
- **Why statements, not a 23-column form:** an analyst records bills and payments; the app derives the 23 model inputs from the last 6 months. That is how a real system works.
- **Pay-status rule (an approximation):** no bill = -2; paid in full = -1; minimum paid = 0; otherwise previous status + 1 (capped at 9). Seeded statements keep the original dataset values.
- **Privacy:** fictional customers only; only the last 4 card digits; avatars instead of photos; a fictional bank brand.

## 5. Backend services and the reason for each
| Service | What it does | Why |
|---|---|---|
| scoring | `add_features()` and `risk_of()` copied unchanged from the prototype | Training and prediction must use identical features; a parity test proves it |
| derive | Builds the 29 model inputs from statements; applies the pay-status rule | Replaces the manual form |
| eligibility | Risk band plus ELIGIBLE / REVIEW / NOT ELIGIBLE and a suggested limit, from settings | Transparent, editable rules on top of the model |
| reasons | Reason codes R01-R08, S01-S04, with "what if this behaviour were healthy" impact points | Explains each score; never uses sex, education, marital status or age |
| flags | Rules F01-F07 ("needs review", never accusations) | Early warning with a human review step and a required note |
| watchlist | Momentum score 0-100 (worsening status, bill growth, falling payments, risk change) | Shows who is getting worse |
| advisor | Forward simulation of good behaviour for 1-6 months; writes nothing | "What would make this customer eligible?" Always labelled a model-based estimate |
| cost | Per-customer expected cost and the Cost Lab curves | Cost-sensitive decisions; the best threshold is chosen on validation data only |
| journey | Level, on-time streak, badges, goals, plain-language reasons | A friendly customer view with no probabilities |

## 6. Pages
Workbench (search and analysis), customer details (profile, statements, charts, history, record statement, flags, advisor, cost view), watchlist, review flags, Cost Lab, journey (customer view), settings (admin view). A "View as" switcher shows the views in demo mode.

## 7. Verified results (from our checks)
- 60 customers, 360 statements, 60 baseline assessments, 23 open flags; watchlist 10 rising / 35 stable / 15 improving.
- Customer 1001 scores 12.8% LOW, ELIGIBLE, suggested limit NT$ 156,000.
- Cost Lab at 5:1: best threshold 0.15, about 49.5% saving (recalculated independently); at 1:1 it is 0.49 and at 20:1 it is 0.04.
- 34 automated tests pass, and they use a separate database, so the real data is unchanged before and after the tests.

## 8. What went wrong and what we learned
1. **Stray test rows in the real database** distorted customer 1001 (risk 19.7% instead of 12.8%). Fix: tests now use `credit_tracker_test`; statements are normalised to the 1st of the month and limited to 20x the credit limit. Lesson: never let tests write to real data.
2. **Windows Application Control blocked a compiled file in SQLAlchemy.** Fix: SQLAlchemy 2.0 pinned.
3. **`python` and `py` were not on PATH.** Fix: always call the environment's Python by full path.
4. **OneDrive** syncs thousands of library files. Fix: the virtual environment lives outside the project.
5. **The agent claimed things it had not run.** Fix: we verified with real output, SQL checks and screenshots.

## 9. Honest limitations (say these in the viva)
- Educational model on 2005 Taiwan data; ROC-AUC about 0.78.
- Eligibility rules, the 5:1 cost ratio and the 20% limit increase are demo assumptions.
- The pay-status rule is an approximation. In the original data a status of -1 describes repayment of the previous month's bill, so a row can read "Paid in full" while the table shows a small outstanding amount.
- Back-filling an older month does not recalculate later statuses.
- No login: anyone who can reach the app can use it. Local demonstration only.
- Flag F05 ("minimum-only months") is common in this dataset, so treat it as informational.
- The advisor is a simulation, not a guarantee.

## 10. Five-minute demo script
1. Workbench: KPI tiles, search `ananya`, pick 1001: gauge, LOW, ELIGIBLE, strengths, charts.
2. Pick 1041 (HIGH): reason codes with impact points and NOT ELIGIBLE.
3. View more details: statements, history, advisor plan, cost view.
4. Watchlist and Review Flags: open a flag, write a note, review it.
5. Cost Lab: move the ratio to 1, 5 and 20 and watch the best threshold change.
6. Switch "View as" to Customer: the Credit Health Journey.
7. Settings: change the limit increase percentage and show the next assessment change.

## 11. Viva questions (short answers)
1. **Why not accuracy?** The classes are imbalanced; use ROC-AUC, PR-AUC, recall, F1 and cost.
2. **What is overfitting?** Memorising training data; prevented with a held-out test set, cross-validation and regularisation.
3. **Why a separate test set?** To measure performance on unseen data.
4. **What is cross-validation?** Rotating train/validation parts to get a stable estimate.
5. **What is multicollinearity and did it matter?** Near-duplicate inputs (the six bill columns). Trees handle it; we summarise with `AVG_BILL`.
6. **What is your innovation?** Behaviour features, risk bands, an eligibility engine, reason codes, a forward-simulation advisor, a cost-sensitive Cost Lab and a review-flag workflow.
7. **Why an ensemble?** The mistakes of different models partly cancel.
8. **How was the threshold chosen without cheating?** On out-of-fold validation predictions only.
9. **What is the cost-optimal threshold?** The cut-off minimising `FN x cost + FP x cost`; for calibrated probabilities `1 / (1 + ratio)`.
10. **Why two thresholds?** F1 for general screening and bands; cost for lending decisions.
11. **What is a reason code?** A short coded explanation of a score, with impact points for analysts.
12. **Why exclude sex, age, education and marital status from reasons?** Decisions should be explained by changeable behaviour, not personal characteristics (fairness).
13. **What does the advisor do?** Simulates future good behaviour, re-scores the shifted 6-month window and reports the earliest eligible month; it never writes data.
14. **Why does `fetch` need a backend?** The browser cannot reach MySQL or load the model, and must not hold passwords.
15. **What is an endpoint?** An address that runs a function and returns JSON.
16. **Why are rules stored in MySQL?** So admins can change them without editing code.
17. **How do you know the app matches the notebook?** Parity tests compare the app's inputs and risk with the original dataset rows and the prototype.
18. **Why no login?** The brief was an interface-focused local demo; the code is structured so authentication can be added as a change request.
19. **What are the limits?** See section 9.
20. **How would you improve it?** More history, real income data, calibration, authentication, drift monitoring.

## 12. Running and sharing (recap)
- Start: `C:\venvs\credit-tracker\Scripts\python.exe -m uvicorn app.main:app --reload`, then open `http://127.0.0.1:8000/`.
- Check tests and data safety: `C:\venvs\credit-tracker\Scripts\python.exe tools\verify_isolation.py`.
- Share: zip the project (without the cache folders), include `db\credit_tracker_full_dump.sql` and `FRIEND_SETUP.md`; friends import the dump into their own MySQL and follow the steps.
- Credits: Yeh, I-C. (2009), UCI Machine Learning Repository, CC BY 4.0; photos are free stock images.
