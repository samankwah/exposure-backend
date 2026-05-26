import unittest

from app.analytics import (
    COUNTRIES,
    dashboard_summary,
    hotspot_threshold,
    hotspots,
    monthly_metrics,
    population_weighted_exposure,
)


class AnalyticsTests(unittest.TestCase):
    def test_population_weighted_exposure_formula(self):
        self.assertEqual(population_weighted_exposure(20, 2_500_000), 50.0)

    def test_hotspot_threshold_uses_upper_quartile_index(self):
        rows = [{"no2": value} for value in [10, 12, 14, 16, 18, 20, 22, 24]]
        self.assertEqual(hotspot_threshold(rows), 22)

    def test_seed_data_loads_for_all_countries(self):
        summary = dashboard_summary("all", 2025)
        self.assertGreater(summary["meanNo2"], 0)
        self.assertEqual(len(COUNTRIES), 12)
        self.assertGreaterEqual(len(hotspots()), len(COUNTRIES))

    def test_monthly_filter_respects_dry_season(self):
        rows = monthly_metrics("gha", 2025, season="dry")
        self.assertEqual({row["season"] for row in rows}, {"dry"})
        self.assertEqual(len(rows), 6)


if __name__ == "__main__":
    unittest.main()
