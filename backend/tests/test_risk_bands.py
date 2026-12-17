from __future__ import annotations

import unittest

from backend.app.risk_bands import RISK_BANDS, RISK_BAND_VERSION, classify_risk


class RiskBandTest(unittest.TestCase):
    def test_unrounded_fraction_cutoffs(self):
        self.assertEqual(
            [classify_risk(value) for value in (0.049999, 0.05, 0.099999, 0.10, 0.199999, 0.20, 0.299999, 0.30)],
            ["Very Low", "Low", "Low", "Moderate", "Moderate", "High", "High", "Very High"],
        )

    def test_invalid_probability_is_rejected(self):
        for value in (-0.01, 1.01, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                classify_risk(value)

    def test_all_five_bands_and_rule_version_are_explicit(self):
        self.assertEqual(RISK_BANDS, ("Very Low", "Low", "Moderate", "High", "Very High"))
        self.assertTrue(RISK_BAND_VERSION)


if __name__ == "__main__":
    unittest.main()
