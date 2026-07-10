import unittest

from app.analytics import (
    COUNTRIES,
    dashboard_summary,
    hotspot_threshold,
    hotspots,
    monthly_metrics,
    population_weighted_exposure,
)
from app.dataset import canonical_risk_label, city_rows, country_rows, get_risk_tier, raw_dataset


class AnalyticsTests(unittest.TestCase):
    def test_population_weighted_exposure_formula(self):
        self.assertEqual(population_weighted_exposure(20, 2_500_000), 50.0)

    def test_hotspot_threshold_uses_upper_quartile_index(self):
        rows = [{"no2": value} for value in [10, 12, 14, 16, 18, 20, 22, 24]]
        self.assertEqual(hotspot_threshold(rows), 22)

    def test_seed_data_loads_for_all_countries(self):
        summary = dashboard_summary("all", 2025)
        self.assertGreater(summary["meanNo2"], 0)
        self.assertEqual(len(COUNTRIES), 15)
        self.assertGreaterEqual(len(hotspots()), len(COUNTRIES))

    def test_monthly_filter_respects_dry_season(self):
        rows = monthly_metrics("gha", 2025, season="dry")
        self.assertEqual({row["season"] for row in rows}, {"dry"})
        self.assertEqual(len(rows), 6)

    def test_cached_dataset_loads_expected_json_files(self):
        self.assertIn("Nigeria", raw_dataset("country-pwe"))
        self.assertIn("Lagos", raw_dataset("cities-pwe"))
        self.assertIn("Annual", raw_dataset("health-impact"))

    def test_reference_npwei_values_are_normalized_from_pwe(self):
        nigeria = next(row for row in country_rows("Annual") if row["country"] == "Nigeria")
        liberia = next(row for row in country_rows("Annual") if row["country"] == "Liberia")
        lagos = next(row for row in city_rows("Annual") if row["name"] == "Lagos")
        bouake = next(row for row in city_rows("Annual") if row["name"] == "Bouak\u00e9")
        city_npwei_values = [row["npwei"] for row in city_rows("Annual")]

        self.assertEqual(nigeria["npwei"], 100)
        self.assertEqual(nigeria["riskLabel"], "Very High")
        self.assertEqual(liberia["npwei"], 0)
        self.assertEqual(lagos["npwei"], 100)
        self.assertEqual(lagos["riskLabel"], "Very High")
        self.assertGreater(bouake["npwei"], 0)
        self.assertLess(bouake["npwei"], lagos["npwei"])
        self.assertEqual(min(city_npwei_values), 0)
        self.assertEqual(max(city_npwei_values), 100)

    def test_risk_labels_are_canonical_and_legacy_aliases_are_accepted(self):
        self.assertEqual(get_risk_tier(19)["label"], "Minimal")
        self.assertEqual(get_risk_tier(20)["label"], "Low")
        self.assertEqual(get_risk_tier(40)["label"], "Moderate")
        self.assertEqual(get_risk_tier(60)["label"], "High")
        self.assertEqual(get_risk_tier(80)["label"], "Very High")
        self.assertEqual(canonical_risk_label("Elevated"), "Low")
        self.assertEqual(canonical_risk_label("Severe/Critical"), "Very High")


if __name__ == "__main__":
    unittest.main()
