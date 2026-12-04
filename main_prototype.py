"""
main.py  -  FastAPI backend for the Credit Card Default Risk app
=================================================================
What this file does:
  1. Loads the model that we trained and saved on Kaggle.
  2. Offers "endpoints" (web addresses) that the website can call:
        GET  /            -> shows the website (index.html)
        GET  /health      -> quick "is the server alive?" check
        GET  /model-info  -> model scores, threshold, settings
        POST /predict     -> risk % + risk level + reasons for ONE client
        POST /whatif      -> compare the client's risk BEFORE and AFTER a change
  3. Explains each prediction (our innovation): the main risk drivers and how much the risk would fall if each were fixed.

How to run it (from the folder that contains this file):
        uvicorn main:app --reload
Then open  http://127.0.0.1:8000/docs  to test every endpoint in the browser.
"""

# ---------------------------------------------------------------------------
# 1. IMPORTS  (tools we borrow from Python libraries)
# ---------------------------------------------------------------------------
import json                                        # to read the .json files saved from the notebook
from pathlib import Path                           # a clean way to work with file/folder paths
from typing import Dict                            # lets us say "a dictionary of text -> number"

import joblib                                      # loads the saved model file
import pandas as pd                                # tables (DataFrames); the model expects a table as input
import sklearn                                     # only used to check the scikit-learn version

from fastapi import FastAPI, HTTPException         # FastAPI = the web framework; HTTPException = send an error to the browser
from fastapi.middleware.cors import CORSMiddleware # CORS = permission for web pages from other addresses to call us
from fastapi.responses import FileResponse         # lets us send an HTML file back to the browser
from pydantic import BaseModel, Field              # BaseModel/Field = describe and VALIDATE the data that comes in

# ---------------------------------------------------------------------------
# 2. LOAD THE SAVED MODEL FILES (done ONCE when the server starts)
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent                 # the folder where main.py lives
MODEL_PATH = BASE_DIR / "credit_default_model.joblib"      # the trained model file
COLUMNS_PATH = BASE_DIR / "feature_columns.json"           # list of columns in the exact order the model needs
INFO_PATH = BASE_DIR / "model_info.json"                   # scores, threshold, median values

for required in (MODEL_PATH, COLUMNS_PATH, INFO_PATH):     # check that all three files exist
    if not required.exists():                              # if one is missing ...
        raise RuntimeError(                                # ... stop the server with a clear message
            f"Missing file: {required.name}. Download it from your Kaggle notebook's Output tab "
            f"and place it next to main.py."
        )

model = joblib.load(MODEL_PATH)                            # load the trained ensemble into memory
with open(COLUMNS_PATH) as f:                              # open the column list file
    FEATURE_COLUMNS = json.load(f)                         # read it into a Python list
with open(INFO_PATH) as f:                                 # open the info file
    MODEL_INFO = json.load(f)                              # read it into a Python dictionary

THRESHOLD = float(MODEL_INFO["threshold"])                 # probability cut-off chosen in the notebook (e.g. 0.29)

trained_version = MODEL_INFO.get("sklearn_version")        # scikit-learn version used on Kaggle
if trained_version and trained_version != sklearn.__version__:   # if it differs from the version installed here ...
    print(                                                 # ... print a warning (a mismatch can break or change results)
        f"WARNING: model was trained with scikit-learn {trained_version} "
        f"but this computer has {sklearn.__version__}. Install the same version."
    )

# ---------------------------------------------------------------------------
# 3. FEATURE ENGINEERING  (must be IDENTICAL to the notebook, Step 5)
# ---------------------------------------------------------------------------
PAY_COLS = ["PAY_1", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]                              # repayment-status columns
BILL_COLS = ["BILL_AMT1", "BILL_AMT2", "BILL_AMT3", "BILL_AMT4", "BILL_AMT5", "BILL_AMT6"]     # bill-amount columns
PAYAMT_COLS = ["PAY_AMT1", "PAY_AMT2", "PAY_AMT3", "PAY_AMT4", "PAY_AMT5", "PAY_AMT6"]         # amount-paid columns


def add_features(data: pd.DataFrame) -> pd.DataFrame:      # takes a table, returns it with 6 new columns
    out = data.copy()                                      # work on a copy; keep the original untouched

    out["UTILIZATION"] = out["BILL_AMT1"] / out["LIMIT_BAL"]                 # share of the credit limit used by the latest bill

    total_bill = out[BILL_COLS].clip(lower=0).sum(axis=1)                    # total billed in 6 months (negative bills ignored)
    total_paid = out[PAYAMT_COLS].sum(axis=1)                                # total paid in 6 months
    out["PAY_RATIO"] = (total_paid / (total_bill + 1)).clip(upper=5)         # paid / billed; +1 avoids dividing by zero; capped at 5

    out["AVG_DELAY"] = out[PAY_COLS].mean(axis=1)                            # average payment-delay status
    out["DELAY_TREND"] = out["PAY_1"] - out["PAY_6"]                         # positive = behaviour getting worse
    out["MONTHS_LATE"] = (out[PAY_COLS] > 0).sum(axis=1)                     # how many of 6 months were late
    out["AVG_BILL"] = out[BILL_COLS].mean(axis=1)                            # typical bill amount
    return out                                                               # return the enlarged table


def make_frame(client: dict) -> pd.DataFrame:              # turn one client (a dictionary) into the model's input table
    raw = pd.DataFrame([client])                           # a table with exactly ONE row
    full = add_features(raw)                               # add the 6 engineered columns
    return full[FEATURE_COLUMNS]                           # keep ONLY the needed columns, in the exact training order


def risk_of(client: dict) -> float:                        # probability of default (0.0 - 1.0) for one client
    return float(model.predict_proba(make_frame(client))[0, 1])   # column 1 = probability of class "default"


def risk_level(p: float) -> str:                           # convert a probability into a friendly label
    if p >= THRESHOLD:                                     # at or above the model's cut-off ...
        return "HIGH"                                      # ... we call the client high risk
    if p >= THRESHOLD * 0.6:                               # between 60% of the cut-off and the cut-off ...
        return "MEDIUM"                                    # ... medium risk (watch list)
    return "LOW"                                           # everything below is low risk


# ---------------------------------------------------------------------------
# 4. INPUT DESCRIPTION  (what data the website must send us)
# ---------------------------------------------------------------------------
class Client(BaseModel):                                   # a "schema": the shape + rules of the incoming data
    LIMIT_BAL: float = Field(..., gt=0, le=10_000_000, description="Credit limit (NT$)")      # must be > 0
    SEX: int = Field(..., ge=1, le=2, description="1 = male, 2 = female")                     # only 1 or 2
    EDUCATION: int = Field(..., ge=1, le=4, description="1 grad school, 2 university, 3 high school, 4 other")
    MARRIAGE: int = Field(..., ge=1, le=3, description="1 married, 2 single, 3 other")
    AGE: int = Field(..., ge=18, le=100, description="Age in years")

    PAY_1: int = Field(..., ge=-2, le=9, description="Latest month status (-2/-1 = on time, 0 = revolving, 1+ = months late)")
    PAY_2: int = Field(..., ge=-2, le=9)                   # status one month earlier
    PAY_3: int = Field(..., ge=-2, le=9)                   # two months earlier
    PAY_4: int = Field(..., ge=-2, le=9)                   # three months earlier
    PAY_5: int = Field(..., ge=-2, le=9)                   # four months earlier
    PAY_6: int = Field(..., ge=-2, le=9)                   # five months earlier

    BILL_AMT1: float = Field(...)                          # latest bill (can be negative if the client overpaid)
    BILL_AMT2: float = Field(...)
    BILL_AMT3: float = Field(...)
    BILL_AMT4: float = Field(...)
    BILL_AMT5: float = Field(...)
    BILL_AMT6: float = Field(...)

    PAY_AMT1: float = Field(..., ge=0)                     # amount paid in the latest month (cannot be negative)
    PAY_AMT2: float = Field(..., ge=0)
    PAY_AMT3: float = Field(..., ge=0)
    PAY_AMT4: float = Field(..., ge=0)
    PAY_AMT5: float = Field(..., ge=0)
    PAY_AMT6: float = Field(..., ge=0)

    model_config = {                                       # example shown in the /docs page ("Try it out" button)
        "json_schema_extra": {
            "example": {
                "LIMIT_BAL": 50000, "SEX": 2, "EDUCATION": 2, "MARRIAGE": 1, "AGE": 29,
                "PAY_1": 2, "PAY_2": 2, "PAY_3": 1, "PAY_4": 0, "PAY_5": 0, "PAY_6": -1,
                "BILL_AMT1": 48000, "BILL_AMT2": 47000, "BILL_AMT3": 45000,
                "BILL_AMT4": 40000, "BILL_AMT5": 38000, "BILL_AMT6": 30000,
                "PAY_AMT1": 0, "PAY_AMT2": 1500, "PAY_AMT3": 1500,
                "PAY_AMT4": 1500, "PAY_AMT5": 2000, "PAY_AMT6": 2000,
            }
        }
    }


class WhatIfRequest(BaseModel):                            # input of /whatif
    client: Client                                         # the original client
    changes: Dict[str, float]                              # e.g. {"PAY_AMT1": 20000, "LIMIT_BAL": 80000}


# ---------------------------------------------------------------------------
# 5. EXPLANATION ENGINE  (our innovation)
# ---------------------------------------------------------------------------
# Idea ("what if this behaviour were healthy?"): for each GROUP of behaviour we build a "healthy version"
# of the client, ask the model again, and measure how much the risk would FALL.
#     risk_drop = client's real risk  -  risk of the healthy version
# The groups with the biggest drop are the MAIN RISK DRIVERS, and they are also actionable advice
# ("if you stop paying late, your risk falls by about 25 points").
# We deliberately do NOT use SEX, EDUCATION, MARRIAGE, AGE or the credit limit as "reasons": a decision
# should be explained by behaviour the client can change, not by personal characteristics.
HEALTHY_UTILIZATION = 0.30                                 # using up to 30% of the limit is considered healthy

DRIVER_KEYS = ["latest_status", "earlier_status", "bills", "repayments"]   # the behaviour groups we examine


def healthy_version(key: str, client: dict) -> dict:       # returns a copy of the client with ONE behaviour fixed
    fixed = dict(client)                                   # copy, so the real client is never changed
    if key == "latest_status":                             # latest month: pretend the payment was on time
        fixed["PAY_1"] = -1
    elif key == "earlier_status":                          # older months: pretend all were on time
        for c in PAY_COLS[1:]:
            fixed[c] = -1
    elif key == "bills":                                   # keep every bill at or below 30% of the credit limit
        for c in BILL_COLS:
            fixed[c] = min(client[c], HEALTHY_UTILIZATION * client["LIMIT_BAL"])
    elif key == "repayments":                              # pretend each month's bill was paid in full
        for bill_col, pay_col in zip(BILL_COLS, PAYAMT_COLS):
            fixed[pay_col] = max(client[pay_col], max(client[bill_col], 0))
    return fixed                                           # the "healthy" client


def describe(key: str, client: dict, feats: dict) -> str:  # builds a human sentence for a group
    if key == "latest_status":                             # --- latest repayment status ---
        v = client["PAY_1"]                                # read the value
        if v > 0:                                          # positive = months late
            return f"Latest payment is {v} month(s) late"
        return "Latest payment: only the minimum was paid (revolving credit)"   # 0 means minimum payment only
    if key == "earlier_status":                            # --- older months ---
        older = [client[c] for c in PAY_COLS[1:]]          # the 5 older statuses
        late = sum(1 for v in older if v > 0)              # how many of them were late
        return f"Late in {late} of the 5 earlier months (worst delay: {max(older)} months)"
    if key == "bills":                                     # --- credit usage ---
        return f"Latest bill uses {feats['UTILIZATION']:.0%} of the credit limit"
    return f"Repaid only {feats['PAY_RATIO']:.0%} of the amount billed over 6 months"   # repayments


def strengths(client: dict, feats: dict) -> list:          # simple rules that list what the client is doing WELL
    good = []                                              # start with an empty list
    if client["PAY_1"] <= -1:                              # on time last month
        good.append("Latest payment was made on time")
    if all(client[c] <= 0 for c in PAY_COLS[1:]):          # no late month among the older five
        good.append("No late payments in the 5 months before")
    if feats["UTILIZATION"] < HEALTHY_UTILIZATION:         # low credit usage
        good.append(f"Low credit usage ({feats['UTILIZATION']:.0%} of the limit)")
    if feats["PAY_RATIO"] >= 0.9:                          # pays (almost) everything that is billed
        good.append(f"Repaid {min(feats['PAY_RATIO'], 1):.0%} of what was billed")
    return good[:3]                                        # at most 3 items


def explain(client: dict, p: float) -> dict:               # returns main risk drivers and strengths
    feats = add_features(pd.DataFrame([client])).iloc[0].to_dict()   # engineered values of this client
    drops = []                                             # one entry per behaviour group
    for key in DRIVER_KEYS:                                # loop over the groups
        healthy = healthy_version(key, client)            # the client with this behaviour fixed
        drops.append((p - risk_of(healthy), key))          # how many probability points the risk would fall
    drops.sort(reverse=True)                               # biggest drop first

    drivers = [                                            # keep groups whose fix would cut risk by 1+ point, top 3
        {"factor": describe(k, client, feats), "risk_drop_points": round(d * 100, 1)}
        for d, k in drops if d >= 0.01
    ][:3]
    return {"main_risk_drivers": drivers, "strengths": strengths(client, feats)}


def full_result(client: dict) -> dict:                     # everything the website needs for ONE client
    p = risk_of(client)                                    # probability of default
    feats = add_features(pd.DataFrame([client])).iloc[0]   # engineered features as a row
    return {
        "risk_probability": round(p, 4),                   # e.g. 0.7234
        "risk_percent": round(p * 100, 1),                 # e.g. 72.3
        "risk_level": risk_level(p),                       # LOW / MEDIUM / HIGH
        "will_default_prediction": bool(p >= THRESHOLD),   # True if above the model's cut-off
        "threshold": THRESHOLD,                            # the cut-off used
        "engineered_features": {                           # our new features, shown on the website
            "credit_utilization": round(float(feats["UTILIZATION"]), 3),
            "payment_ratio": round(float(feats["PAY_RATIO"]), 3),
            "average_delay": round(float(feats["AVG_DELAY"]), 2),
            "delay_trend": int(feats["DELAY_TREND"]),
            "months_late": int(feats["MONTHS_LATE"]),
        },
        "explanation": explain(client, p),                 # the reasons
    }


# ---------------------------------------------------------------------------
# 6. THE WEB APPLICATION AND ITS ENDPOINTS
# ---------------------------------------------------------------------------
app = FastAPI(                                             # create the application object
    title="Credit Card Default Risk API",                  # name shown in /docs
    description="Predicts the probability that a credit-card client defaults next month, and explains why.",
    version="1.0.0",
)

app.add_middleware(                                        # allow browsers to call the API from any web address
    CORSMiddleware,
    allow_origins=["*"],                                   # any origin (fine for a college demo)
    allow_methods=["*"],                                   # GET, POST, ...
    allow_headers=["*"],                                   # any request headers
)


@app.get("/")                                              # runs when someone opens http://127.0.0.1:8000/
def home():
    page = BASE_DIR / "index.html"                         # the website file we will create in the next step
    if page.exists():                                      # if it exists ...
        return FileResponse(page)                          # ... send it to the browser
    return {"message": "API is running. index.html not found yet; open /docs to test the API."}


@app.get("/health")                                        # simple "is it alive?" check
def health():
    return {"status": "ok", "model": MODEL_INFO["model_type"], "threshold": THRESHOLD}


@app.get("/model-info")                                    # shows how good the model is
def model_info():
    return {
        "model_type": MODEL_INFO["model_type"],
        "threshold": THRESHOLD,
        "test_metrics": MODEL_INFO["test_metrics"],
        "number_of_features": len(FEATURE_COLUMNS),
    }


@app.post("/predict")                                      # runs when the website SENDS client data
def predict(client: Client):                               # FastAPI checks the data against the Client rules first
    try:
        return full_result(client.model_dump())            # model_dump() converts the validated object to a dictionary
    except Exception as e:                                 # any unexpected problem ...
        raise HTTPException(status_code=500, detail=f"Prediction failed: {e}")   # ... becomes a clean error message


@app.post("/whatif")                                       # compares risk before and after a change
def whatif(req: WhatIfRequest):
    original = req.client.model_dump()                     # the client's real data as a dictionary
    unknown = [k for k in req.changes if k not in original]   # any field names that do not exist?
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown field(s): {unknown}")

    changed = {**original, **req.changes}                  # copy the original and overwrite the changed fields
    for k in PAY_COLS + ["SEX", "EDUCATION", "MARRIAGE", "AGE"]:   # these fields must stay whole numbers
        changed[k] = int(changed[k])
    try:
        Client(**changed)                                  # run the SAME validation rules on the changed data
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Invalid change: {e}")

    before = risk_of(original)                             # risk with the original data
    after = risk_of(changed)                               # risk with the changed data
    return {
        "before_percent": round(before * 100, 1),
        "after_percent": round(after * 100, 1),
        "change_in_points": round((after - before) * 100, 1),   # negative = risk went DOWN
        "before_level": risk_level(before),
        "after_level": risk_level(after),
    }

