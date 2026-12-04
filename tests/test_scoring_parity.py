"""
tests/test_scoring_parity.py - Verify app/services/scoring.py matches main_prototype.py.
"""

import pandas as pd
import pytest

import main_prototype
from app.services import scoring

# Three distinct sample client profiles: low-risk, medium-risk, and high-risk
SAMPLE_CLIENTS = [
    {
        "LIMIT_BAL": 200000, "SEX": 2, "EDUCATION": 1, "MARRIAGE": 2, "AGE": 34,
        "PAY_1": -1, "PAY_2": -1, "PAY_3": -1, "PAY_4": -1, "PAY_5": -1, "PAY_6": -1,
        "BILL_AMT1": 12000, "BILL_AMT2": 15000, "BILL_AMT3": 11000,
        "BILL_AMT4": 14000, "BILL_AMT5": 10000, "BILL_AMT6": 9000,
        "PAY_AMT1": 12000, "PAY_AMT2": 15000, "PAY_AMT3": 11000,
        "PAY_AMT4": 14000, "PAY_AMT5": 10000, "PAY_AMT6": 9000,
    },
    {
        "LIMIT_BAL": 80000, "SEX": 1, "EDUCATION": 2, "MARRIAGE": 1, "AGE": 41,
        "PAY_1": 0, "PAY_2": 0, "PAY_3": 0, "PAY_4": 1, "PAY_5": 0, "PAY_6": -1,
        "BILL_AMT1": 52000, "BILL_AMT2": 49000, "BILL_AMT3": 45000,
        "BILL_AMT4": 43000, "BILL_AMT5": 38000, "BILL_AMT6": 30000,
        "PAY_AMT1": 2600, "PAY_AMT2": 2500, "PAY_AMT3": 2200,
        "PAY_AMT4": 0, "PAY_AMT5": 2000, "PAY_AMT6": 30000,
    },
    {
        "LIMIT_BAL": 50000, "SEX": 2, "EDUCATION": 2, "MARRIAGE": 1, "AGE": 29,
        "PAY_1": 2, "PAY_2": 2, "PAY_3": 1, "PAY_4": 0, "PAY_5": 0, "PAY_6": -1,
        "BILL_AMT1": 48000, "BILL_AMT2": 47000, "BILL_AMT3": 45000,
        "BILL_AMT4": 40000, "BILL_AMT5": 38000, "BILL_AMT6": 30000,
        "PAY_AMT1": 0, "PAY_AMT2": 1500, "PAY_AMT3": 1500,
        "PAY_AMT4": 1500, "PAY_AMT5": 2000, "PAY_AMT6": 2000,
    },
]


@pytest.mark.parametrize("client", SAMPLE_CLIENTS)
def test_add_features_parity(client):
    """Engineered features in scoring.py must match main_prototype.py exactly."""
    df_in = pd.DataFrame([client])
    expected = main_prototype.add_features(df_in)
    actual = scoring.add_features(df_in)
    pd.testing.assert_frame_equal(actual, expected)


@pytest.mark.parametrize("client", SAMPLE_CLIENTS)
def test_risk_probability_parity(client):
    """Predicted default probability in scoring.py must match main_prototype.py."""
    expected_p = main_prototype.risk_of(client)
    actual_p = scoring.risk_of(client)
    assert actual_p == pytest.approx(expected_p, abs=1e-12)

