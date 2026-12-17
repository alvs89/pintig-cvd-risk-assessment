"""Versioned display-only risk grouping shared by API and research records."""
from __future__ import annotations

import math

RISK_BAND_VERSION = "WHO-2019-CVD-CATEGORIES-1.0"
RISK_BANDS = ("Very Low", "Low", "Moderate", "High", "Very High")


def classify_risk(probability: float) -> str:
    """Classify an unrounded probability stored as a fraction in [0, 1]."""
    if not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("Probability must be a finite fraction in [0, 1].")
    if probability < 0.05:
        return "Very Low"
    if probability < 0.10:
        return "Low"
    if probability < 0.20:
        return "Moderate"
    if probability < 0.30:
        return "High"
    return "Very High"
