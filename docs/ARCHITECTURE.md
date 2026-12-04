# System Architecture (`CRD`)

> **Local Demonstration Only:** This app is built for local educational demonstration. It has no login, passwords, or access control.

## 1. System Overview

```mermaid
flowchart LR
    Browser["Browser (HTML / CSS / JS fetch)"] -->|HTTP JSON| FastAPI["FastAPI Backend (app/main.py)"]
    FastAPI --> Routers["API Routers (/api/*)"]
    Routers --> Services["Services (scoring, derive, eligibility, reasons, flags, watchlist, advisor, cost, journey)"]
    Services -->|SQLAlchemy + PyMySQL| MySQL["MySQL 8 (credit_tracker)"]
    Services -->|joblib + pandas| Model["Pre-trained sklearn Ensemble (credit_default_model.joblib)"]
    Services -->|pandas + numpy| CSV["data/cost_curve_data.csv"]
    Browser -->|fetch JSON| Config["config/ (brand.json, views.json, journey.json)"]
```

## 2. Database Tables & Relations (`credit_tracker`)

```mermaid
erDiagram
    customers ||--o{ statements : "has monthly"
    customers ||--o{ assessments : "has history"
    customers ||--o{ flags : "triggers"
    statements ||--o{ flags : "linked to"

    customers {
        int id PK "starts at 1001"
        varchar full_name
        tinyint sex "1 or 2"
        tinyint education "1..4"
        tinyint marriage "1..3"
        tinyint age "18..100"
        decimal credit_limit
        char card_last4 "last 4 only"
        varchar avatar_key
        enum status "active or blocked"
    }
    statements {
        int id PK
        int customer_id FK
        date statement_month
        decimal bill_amount
        decimal amount_paid
        tinyint pay_status "-2..9"
    }
    assessments {
        bigint id PK
        int customer_id FK
        datetime run_at
        decimal risk_probability
        enum risk_band "LOW, MEDIUM, HIGH"
        enum decision "ELIGIBLE, REVIEW, NOT ELIGIBLE"
        decimal suggested_limit
        json snapshot
    }
    reason_codes {
        varchar code PK "R01..R08, S01..S04"
        enum kind "risk or strength"
        varchar title
        varchar analyst_text
        varchar customer_text
    }
    flags {
        int id PK
        int customer_id FK
        int statement_id FK
        varchar flag_code "F01..F07"
        enum severity "low, medium, high"
        varchar detail
        enum status "open, reviewed, dismissed"
    }
    settings {
        varchar setting_key PK
        json setting_value
        timestamp updated_at
        varchar updated_by
    }
```

## 3. Request Flow (`POST /api/customers/{id}/assess`)

```mermaid
sequenceDiagram
    participant U as Browser (workbench.js)
    participant A as FastAPI (customers.py)
    participant D as MySQL (credit_tracker)
    participant M as ML Model (scoring.py)

    U->>A: fetch POST /api/customers/1001/assess
    A->>D: SELECT customer + latest 6 statements + settings
    D-->>A: rows (newest statement first)
    A->>M: build_model_inputs() -> add_features() -> predict_proba()
    M-->>A: risk_probability (0.0 to 1.0)
    A->>A: evaluate_eligibility() + build_reason_codes()
    A->>D: INSERT INTO assessments (snapshot JSON)
    A-->>U: JSON (risk, band, decision, metrics, reason_codes)
    U->>U: Escape text & render gauge, chips, and SVG chart
```

## 4. Plain-English Walkthrough
1. **Browser (`static/`):** Plain HTML/CSS/JS loads `config/brand.json` and `config/views.json` to draw the shared navigation bar. When you search a customer, `fetch()` calls the FastAPI backend.
2. **Routers (`app/routers/`):** FastAPI validates incoming IDs and payloads with Pydantic (`app/schemas.py`) and passes work to the service layer.
3. **Services (`app/services/`):** Each service has one job—building the 23 inputs (`derive.py`), running the frozen model (`scoring.py`), checking policy (`eligibility.py`), explaining drivers (`reasons.py`), flagging anomalies (`flags.py`), ranking momentum (`watchlist.py`), simulating future months (`advisor.py`), computing cost (`cost.py`), and formatting the customer journey (`journey.py`).
4. **MySQL (`credit_tracker`):** Stores all customers, monthly statements, assessment history, reason-code texts, flags, and editable JSON business rules (`settings`).
