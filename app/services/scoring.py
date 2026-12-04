"""
app/services/scoring.py - Model loading, feature engineering, and risk scoring.

The add_features() function is kept IDENTICAL to main_prototype.py so that
model predictions match the trained notebook and prototype 100%.
"""

import json
from typing import Any, Dict, List, Optional, Tuple

import joblib
import pandas as pd
import sklearn

from app.config import settings

# Exact column groups expected by the trained model
PAY_COLS: List[str] = ["PAY_1", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]
BILL_COLS: List[str] = [
    "BILL_AMT1", "BILL_AMT2", "BILL_AMT3",
    "BILL_AMT4", "BILL_AMT5", "BILL_AMT6",
]
PAYAMT_COLS: List[str] = [
    "PAY_AMT1", "PAY_AMT2", "PAY_AMT3",
    "PAY_AMT4", "PAY_AMT5", "PAY_AMT6",
]

# Module-level cache populated on first load
_model: Any = None
_feature_columns: Optional[List[str]] = None
_model_info: Optional[Dict[str, Any]] = None
_load_error: Optional[str] = None


def load_model_artifacts() -> Tuple[bool, Optional[str]]:
    """
    Load the trained model, feature column order, and model_info.json once.

    Returns:
        (True, None) if loaded successfully, else (False, error_message).
    """
    global _model, _feature_columns, _model_info, _load_error

    if _model is not None and _feature_columns is not None and _model_info is not None:
        return True, None

    missing = [
        p.name
        for p in (settings.model_path, settings.columns_path, settings.model_info_path)
        if not p.exists()
    ]
    if missing:
        _load_error = f"Missing model artifact(s): {', '.join(missing)}"
        return False, _load_error

    try:
        _model = joblib.load(settings.model_path)
        with open(settings.columns_path, encoding="utf-8") as f:
            _feature_columns = json.load(f)
        with open(settings.model_info_path, encoding="utf-8") as f:
            _model_info = json.load(f)
        _load_error = None
        return True, None
    except Exception as exc:
        _load_error = f"Failed to load model artifacts: {exc}"
        return False, _load_error


def get_model_status() -> Dict[str, Any]:
    """Return model load state and scikit-learn version check against model_info.json."""
    loaded, err = load_model_artifacts()
    expected_version = _model_info.get("sklearn_version") if _model_info else None
    installed_version = sklearn.__version__
    version_match = (expected_version == installed_version) if expected_version else None

    return {
        "loaded": loaded,
        "model_name": (
            _model_info.get("model_name") or _model_info.get("model_type")
            if _model_info
            else None
        ),
        "expected_sklearn_version": expected_version,
        "installed_sklearn_version": installed_version,
        "version_match": version_match,
        "error": err,
    }


def add_features(data: pd.DataFrame) -> pd.DataFrame:
    """
    Create the 6 engineered features from raw 6-month statement columns.
    Kept identical to main_prototype.py.
    """
    out = data.copy()

    out["UTILIZATION"] = out["BILL_AMT1"] / out["LIMIT_BAL"]

    total_bill = out[BILL_COLS].clip(lower=0).sum(axis=1)
    total_paid = out[PAYAMT_COLS].sum(axis=1)
    out["PAY_RATIO"] = (total_paid / (total_bill + 1)).clip(upper=5)

    out["AVG_DELAY"] = out[PAY_COLS].mean(axis=1)
    out["DELAY_TREND"] = out["PAY_1"] - out["PAY_6"]
    out["MONTHS_LATE"] = (out[PAY_COLS] > 0).sum(axis=1)
    out["AVG_BILL"] = out[BILL_COLS].mean(axis=1)
    return out


def make_frame(client: Dict[str, Any]) -> pd.DataFrame:
    """Convert one client dictionary into the exact ordered DataFrame for the model."""
    loaded, err = load_model_artifacts()
    if not loaded:
        raise RuntimeError(err or "Model artifacts are not loaded.")

    raw = pd.DataFrame([client])
    full = add_features(raw)
    return full[_feature_columns]


def risk_of(client: Dict[str, Any]) -> float:
    """Return the predicted probability of default (0.0 to 1.0) for one client."""
    frame = make_frame(client)
    return float(_model.predict_proba(frame)[0, 1])

