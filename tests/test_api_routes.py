import unittest

from app.main import (
    app,
    get_dashboard_summary,
    get_dataset_adapted,
    get_dataset_cities_pwe,
    get_dataset_country_pwe,
    get_dataset_health_impact,
    get_dataset_summary,
    get_favicon,
    get_root,
)


class ApiRouteTests(unittest.TestCase):
    def test_root_endpoint_returns_service_metadata(self):
        body = get_root()

        self.assertEqual(body["name"], "West Africa NO2 Exposure API")
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["health"], "/healthz")
        self.assertIn("/api/dashboard/summary", body["api"])

    def test_browser_favicon_routes_are_registered(self):
        favicon_paths = {
            route.path
            for route in app.routes
            if getattr(route, "endpoint", None) is get_favicon
        }

        self.assertEqual(favicon_paths, {"/favicon.ico", "/favicon.png"})

    def test_favicon_response_is_cacheable_png(self):
        response = get_favicon()

        self.assertEqual(response.media_type, "image/png")
        self.assertEqual(response.headers["cache-control"], "public, max-age=86400")
        self.assertGreater(len(response.body), 0)

    def test_raw_dataset_endpoints_return_expected_top_level_keys(self):
        self.assertIn("Nigeria", get_dataset_country_pwe())
        self.assertIn("Lagos", get_dataset_cities_pwe())
        self.assertIn("Annual", get_dataset_health_impact())
        self.assertIn("years_covered", get_dataset_summary())
        self.assertEqual(get_dataset_summary()["no2_units"], "molec cm-2")
        self.assertIn("Low", get_dataset_health_impact()["Annual"]["tier_populations_millions"])
        self.assertIn("Very High", get_dataset_health_impact()["Annual"]["tier_populations_millions"])

    def test_adapted_dataset_endpoint_includes_normalized_rows(self):
        body = get_dataset_adapted()

        self.assertEqual(body["countryRows"]["Annual"][0]["country"], "Nigeria")
        self.assertEqual(body["countryRows"]["Annual"][0]["npwei"], 100)
        self.assertEqual(body["cityRows"]["Annual"][0]["name"], "Lagos")
        self.assertEqual(body["cityRows"]["Annual"][0]["npwei"], 100)

    def test_legacy_summary_shape_is_preserved(self):
        response = get_dashboard_summary()

        self.assertEqual(
            set(response),
            {"meanNo2", "deltaNo2", "populationExposure", "fireCount", "hotspotThreshold", "topQuartileHotspots"},
        )


if __name__ == "__main__":
    unittest.main()
