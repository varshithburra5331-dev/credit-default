# Known Limitations & Scope

1. **Local Demonstration Only (No Authentication):**  
   There is no login, password, session, cookie, or role-based access control. The `"View as"` switcher is a UI demo control, not a security boundary.
2. **Not for Real Lending Decisions:**  
   All customers (`1001`–`1060`) are fictional, and all outputs are for educational demonstration only.
3. **2005 Taiwan Dataset:**  
   The model was trained on the UCI *"Default of Credit Card Clients"* (Taiwan, 2005) dataset; spending habits, inflation, and currency (`NT$`) do not reflect modern portfolios.
4. **Model Performance (~0.78 ROC-AUC):**  
   With `ROC-AUC = 0.7781` and `F1 = 0.5313`, the model is a statistical risk signal, not a guarantee of future repayment or default.
5. **Demo Eligibility & Cost Assumptions:**  
   The eligibility thresholds (`max_months_late = 0`, `max_utilization = 0.80`, `increase_percent = 20`) and cost matrix (`FN = 5`, `FP = 1`, `unit_value = NT$ 1,000`) are educational assumptions.
6. **Approximate Pay-Status Rule:**  
   Newly recorded statements derive `pay_status` (`-2..9`) from `bill_amount`, `amount_paid`, and `minimum_due_percent` as an approximation of the original dataset's coding.
7. **Forward Simulation Is an Estimate:**  
   The Path-to-Eligibility Advisor simulates hypothetical future months in memory and is explicitly labeled *"Model-based estimate, not a guarantee."*
