import unittest

from app.main import app, get_favicon, get_root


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


if __name__ == "__main__":
    unittest.main()
