import asyncio
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.routing import serialize_response

from app.main import (
    FRONTEND_ALLOWED_ORIGINS,
    FRONTEND_DEV_ORIGIN_REGEX,
    MAP_GRID_DATA_CACHE_CONTROL,
    MAP_METADATA_CACHE_CONTROL,
    PRODUCTION_FRONTEND_ORIGIN,
    app,
    get_dashboard_summary,
    get_dataset_adapted,
    get_dataset_cities_pwe,
    get_dataset_country_pwe,
    get_dataset_health_impact,
    get_dataset_summary,
    get_favicon,
    get_map_no2_metadata,
    get_map_no2_grid,
    get_map_no2_grid_metadata,
    get_map_no2_tile,
    get_root,
    parse_allowed_origins,
)
from app.grid_map import clear_no2_grid_cache
from app.map_tiles import clear_map_tile_cache
from app.schemas import DatasetAdaptedResponse


class ApiRouteTests(unittest.TestCase):
    def test_root_endpoint_returns_service_metadata(self):
        body = get_root()

        self.assertEqual(body["name"], "West Africa NO2 Exposure API")
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["health"], "/healthz")
        self.assertIn("/api/dashboard/summary", body["api"])
        self.assertIn("/api/map/no2/metadata", body["api"])
        self.assertIn("/api/map/no2/grid/metadata", body["api"])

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

    def test_cors_allows_next_fallback_dev_port(self):
        cors_middleware = next(middleware for middleware in app.user_middleware if middleware.cls is CORSMiddleware)

        self.assertEqual(cors_middleware.kwargs["allow_origin_regex"], FRONTEND_DEV_ORIGIN_REGEX)
        self.assertRegex("http://localhost:3001", re.compile(FRONTEND_DEV_ORIGIN_REGEX))
        self.assertRegex("http://127.0.0.1:3001", re.compile(FRONTEND_DEV_ORIGIN_REGEX))
        self.assertNotRegex("http://example.com:3001", re.compile(FRONTEND_DEV_ORIGIN_REGEX))

    def test_cors_defaults_include_production_frontend_origin(self):
        cors_middleware = next(middleware for middleware in app.user_middleware if middleware.cls is CORSMiddleware)

        self.assertIn(PRODUCTION_FRONTEND_ORIGIN, FRONTEND_ALLOWED_ORIGINS)
        self.assertIn(PRODUCTION_FRONTEND_ORIGIN, cors_middleware.kwargs["allow_origins"])
        self.assertIn("http://localhost:3000", cors_middleware.kwargs["allow_origins"])
        self.assertEqual(
            parse_allowed_origins("https://example.com, http://localhost:3000/"),
            ["https://example.com", "http://localhost:3000"],
        )

    def test_gzip_middleware_is_enabled_for_large_responses(self):
        gzip_middleware = next(middleware for middleware in app.user_middleware if middleware.cls is GZipMiddleware)

        self.assertEqual(gzip_middleware.kwargs["minimum_size"], 1000)

    def test_dataset_adapted_preflight_allows_production_frontend_origin(self):
        response = request_app(
            "OPTIONS",
            "/api/dataset/adapted",
            {
                "Origin": PRODUCTION_FRONTEND_ORIGIN,
                "Access-Control-Request-Method": "GET",
            },
        )

        self.assertEqual(response["status"], 200)
        self.assertEqual(response["headers"]["access-control-allow-origin"], PRODUCTION_FRONTEND_ORIGIN)

    def test_dataset_adapted_get_allows_production_frontend_origin(self):
        response = request_app("GET", "/api/dataset/adapted", {"Origin": PRODUCTION_FRONTEND_ORIGIN})

        self.assertEqual(response["status"], 200)
        self.assertEqual(response["headers"]["access-control-allow-origin"], PRODUCTION_FRONTEND_ORIGIN)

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

    def test_adapted_dataset_response_matches_schema(self):
        response = DatasetAdaptedResponse.model_validate(get_dataset_adapted())

        self.assertEqual(response.countryRows["Annual"][0].country, "Nigeria")
        self.assertEqual(response.cityRows["Annual"][0].name, "Lagos")

    def test_map_metadata_endpoint_returns_tile_cache_contract(self):
        with patched_map_tile_cache() as root:
            metadata_path = root / "metadata.json"
            metadata_path.write_text(json.dumps(sample_map_metadata()), encoding="utf-8")
            clear_map_tile_cache()

            body = get_map_no2_metadata()

        self.assertEqual(body["availableYears"], [2024])
        self.assertEqual(body["availableSeasons"], ["Annual"])
        self.assertEqual(body["tileUrlTemplate"], "/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt")
        self.assertEqual(body["units"]["log10PixelExposure"], "log10(molec cm-2 people)")
        self.assertEqual(body["bounds"], [-1.0, 4.0, 1.0, 6.0])
        self.assertEqual(body["visualDensityThresholdPeoplePerKm2"], 0.0)
        self.assertEqual(body["visualPixelExposureThreshold"], {"field": "pixel_exposure", "minExclusive": 0.0})
        self.assertEqual(body["displayQuantiles"], {"field": "log10_pixel_exposure", "lower": 0.02, "upper": 0.98})
        self.assertEqual(body["displayRangesBySeasonYear"]["Annual"]["2024"]["log10PixelExposure"]["p02"], 18.1)
        self.assertEqual(body["featureCounts"], {"Annual:2024": 2})

    def test_map_metadata_route_omits_null_optional_season_year_definition(self):
        with patched_map_tile_cache() as root:
            metadata = sample_map_metadata()
            metadata["seasonYearDefinition"] = None
            metadata_path = root / "metadata.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            clear_map_tile_cache()

            body = get_map_no2_metadata()
            serialized = serialize_route_response("/api/map/no2/metadata", body)

        self.assertNotIn("seasonYearDefinition", serialized)

    def test_map_metadata_endpoint_returns_no_content_without_tile_cache(self):
        with patched_map_tile_cache():
            response = get_map_no2_metadata()

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.body, b"")

    def test_map_metadata_http_response_is_cacheable(self):
        with patched_map_tile_cache() as root:
            metadata_path = root / "metadata.json"
            metadata_path.write_text(json.dumps(sample_map_metadata()), encoding="utf-8")
            clear_map_tile_cache()

            response = request_app("GET", "/api/map/no2/metadata", {})

        self.assertEqual(response["status"], 200)
        self.assertEqual(response["headers"]["cache-control"], MAP_METADATA_CACHE_CONTROL)

    def test_map_tile_endpoint_returns_mvt_content_type_for_cached_tile(self):
        with patched_map_tile_cache() as root:
            tile_path = root / "Annual" / "2024" / "4" / "8" / "7.mvt"
            tile_path.parent.mkdir(parents=True, exist_ok=True)
            tile_path.write_bytes(b"mvt")

            response = get_map_no2_tile("Annual", 2024, 4, 8, 7)

        self.assertEqual(response.media_type, "application/vnd.mapbox-vector-tile")
        self.assertEqual(response.headers["cache-control"], "public, max-age=86400, immutable")
        self.assertEqual(response.body, b"mvt")

    def test_repository_djf_2025_tile_route_returns_non_empty_mvt_bytes(self):
        response = get_map_no2_tile("DJF", 2025, 4, 7, 7)

        self.assertEqual(response.media_type, "application/vnd.mapbox-vector-tile")
        self.assertGreater(len(response.body), 0)

    def test_map_tile_endpoint_returns_no_content_for_valid_missing_tile(self):
        with patched_map_tile_cache():
            response = get_map_no2_tile("Annual", 2024, 4, 8, 7)

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers["cache-control"], "public, max-age=86400, immutable")
        self.assertEqual(response.body, b"")

    def test_map_tile_endpoint_rejects_unsafe_season_path(self):
        with patched_map_tile_cache():
            with self.assertRaises(HTTPException) as context:
                get_map_no2_tile("../Annual", 2024, 4, 8, 7)

        self.assertEqual(context.exception.status_code, 404)

    def test_map_grid_metadata_endpoint_returns_grid_cache_contract(self):
        with patched_no2_grid_cache() as root:
            metadata_path = root / "metadata.json"
            metadata_path.write_text(json.dumps(sample_grid_metadata()), encoding="utf-8")
            clear_no2_grid_cache()

            body = get_map_no2_grid_metadata()

        self.assertEqual(body["availableYears"], [2024])
        self.assertEqual(body["availableSeasons"], ["Annual"])
        self.assertEqual(body["dataUrlTemplate"], "/api/map/no2/grid/{season}/{year}.json")
        self.assertEqual(body["valueField"], "log10_pixel_exposure")
        self.assertEqual(body["units"]["pixelExposure"], "molec cm-2 people")
        self.assertEqual(body["displayLog10PixelExposure"], {"min": 18.1, "max": 18.9, "p02": 18.1, "p98": 18.9})
        self.assertEqual(body["displayRangesBySeasonYear"]["Annual"]["2024"]["log10PixelExposure"]["p98"], 18.9)
        self.assertEqual(body["displayQuantiles"], {"field": "log10_pixel_exposure", "lower": 0.02, "upper": 0.98})
        self.assertEqual(body["visualDensityThresholdPeoplePerKm2"], 0.0)
        self.assertEqual(body["visualPixelExposureMin"], 0.0)
        self.assertEqual(body["visualPixelExposureThreshold"], {"field": "pixel_exposure", "minExclusive": 0.0})
        self.assertEqual(body["featureCounts"], {"Annual:2024": 2})

    def test_map_grid_metadata_route_omits_null_optional_season_year_definition(self):
        with patched_no2_grid_cache() as root:
            metadata = sample_grid_metadata()
            metadata["seasonYearDefinition"] = None
            metadata["rangesBySeasonYear"] = None
            metadata_path = root / "metadata.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            clear_no2_grid_cache()

            body = get_map_no2_grid_metadata()
            serialized = serialize_route_response("/api/map/no2/grid/metadata", body)

        self.assertNotIn("seasonYearDefinition", serialized)
        self.assertNotIn("rangesBySeasonYear", serialized)

    def test_map_grid_metadata_endpoint_returns_no_content_without_cache(self):
        with patched_no2_grid_cache():
            response = get_map_no2_grid_metadata()

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.body, b"")

    def test_map_grid_http_responses_are_cacheable(self):
        with patched_no2_grid_cache() as root:
            metadata_path = root / "metadata.json"
            grid_path = root / "Annual" / "2024.json"
            grid_path.parent.mkdir(parents=True, exist_ok=True)
            metadata_path.write_text(json.dumps(sample_grid_metadata()), encoding="utf-8")
            grid_path.write_text(json.dumps(sample_grid_geojson()), encoding="utf-8")
            clear_no2_grid_cache()

            metadata_response = request_app("GET", "/api/map/no2/grid/metadata", {})
            grid_response = request_app("GET", "/api/map/no2/grid/Annual/2024.json", {})

        self.assertEqual(metadata_response["status"], 200)
        self.assertEqual(metadata_response["headers"]["cache-control"], MAP_METADATA_CACHE_CONTROL)
        self.assertEqual(grid_response["status"], 200)
        self.assertEqual(grid_response["headers"]["cache-control"], MAP_GRID_DATA_CACHE_CONTROL)

    def test_repository_grid_cache_exposes_generated_metadata(self):
        clear_no2_grid_cache()

        body = get_map_no2_grid_metadata()

        self.assertEqual(body["availableYears"], [2024, 2025])
        self.assertEqual(body["availableSeasons"], ["Annual", "DJF", "JJA"])
        self.assertIn("2025", body["rangesBySeasonYear"]["Annual"])
        self.assertIn("2025", body["displayRangesBySeasonYear"]["DJF"])
        self.assertGreater(body["featureCounts"]["JJA:2025"], 0)

    def test_map_grid_endpoint_returns_cached_geojson(self):
        with patched_no2_grid_cache() as root:
            grid_path = root / "Annual" / "2024.json"
            grid_path.parent.mkdir(parents=True, exist_ok=True)
            grid_path.write_text(json.dumps(sample_grid_geojson()), encoding="utf-8")
            clear_no2_grid_cache()

            body = get_map_no2_grid("Annual", 2024)

        self.assertEqual(body["type"], "FeatureCollection")
        self.assertEqual(body["features"][0]["properties"]["log10_pixel_exposure"], 19.0)

    def test_map_grid_endpoint_rejects_unsafe_season_path(self):
        with patched_no2_grid_cache():
            with self.assertRaises(HTTPException) as context:
                get_map_no2_grid("../Annual", 2024)

        self.assertEqual(context.exception.status_code, 404)

    def test_legacy_summary_shape_is_preserved(self):
        response = get_dashboard_summary()

        self.assertEqual(
            set(response),
            {"meanNo2", "deltaNo2", "populationExposure", "fireCount", "hotspotThreshold", "topQuartileHotspots"},
        )


def serialize_route_response(path: str, body: dict) -> dict:
    route = next(route for route in app.routes if getattr(route, "path", None) == path and "GET" in getattr(route, "methods", set()))
    return asyncio.run(
        serialize_response(
            field=route.response_field,
            response_content=body,
            include=route.response_model_include,
            exclude=route.response_model_exclude,
            by_alias=route.response_model_by_alias,
            exclude_unset=route.response_model_exclude_unset,
            exclude_defaults=route.response_model_exclude_defaults,
            exclude_none=route.response_model_exclude_none,
            is_coroutine=True,
        )
    )


def request_app(method: str, path: str, headers: dict[str, str]) -> dict:
    return asyncio.run(asgi_request_app(method, path, headers))


async def asgi_request_app(method: str, path: str, headers: dict[str, str]) -> dict:
    request_messages = [{"type": "http.request", "body": b"", "more_body": False}]
    sent_messages: list[dict] = []

    async def receive() -> dict:
        if request_messages:
            return request_messages.pop(0)
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        sent_messages.append(message)

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "headers": [(key.lower().encode("latin-1"), value.encode("latin-1")) for key, value in headers.items()],
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
        },
        receive,
        send,
    )

    start = next(message for message in sent_messages if message["type"] == "http.response.start")
    body = b"".join(message.get("body", b"") for message in sent_messages if message["type"] == "http.response.body")
    return {
        "status": start["status"],
        "headers": {key.decode("latin-1"): value.decode("latin-1") for key, value in start["headers"]},
        "body": body,
    }


def sample_map_metadata() -> dict:
    return {
        "availableYears": [2024],
        "availableSeasons": ["Annual"],
        "tileUrlTemplate": "/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt",
        "bounds": [-1.0, 4.0, 1.0, 6.0],
        "minzoom": 4,
        "maxzoom": 8,
        "layerName": "no2_pixels",
        "valueField": "log10_pixel_exposure",
        "no2Column": {"min": 1.0e15, "max": 2.0e15},
        "populationCount": {"min": 1000, "max": 5000},
        "pixelExposure": {"min": 1.0e18, "max": 1.0e19},
        "log10PixelExposure": {"min": 18.0, "max": 19.0},
        "displayLog10PixelExposure": {"min": 18.1, "max": 18.9, "p02": 18.1, "p98": 18.9},
        "displayRangesBySeasonYear": {
            "Annual": {
                "2024": {
                    "log10PixelExposure": {"min": 18.1, "max": 18.9, "p02": 18.1, "p98": 18.9},
                }
            }
        },
        "displayQuantiles": {"field": "log10_pixel_exposure", "lower": 0.02, "upper": 0.98},
        "visualDensityThresholdPeoplePerKm2": 0.0,
        "visualPixelExposureMin": 0.0,
        "visualPixelExposureThreshold": {
            "field": "pixel_exposure",
            "minExclusive": 0.0,
        },
        "featureCounts": {"Annual:2024": 2},
        "units": {
            "no2Column": "molec cm-2",
            "populationCount": "people",
            "pixelExposure": "molec cm-2 people",
            "log10PixelExposure": "log10(molec cm-2 people)",
            "npwei": "normalized 0-100 index",
        },
        "generatedAt": "2026-01-01T00:00:00+00:00",
    }


def sample_grid_metadata() -> dict:
    return {
        "availableYears": [2024],
        "availableSeasons": ["Annual"],
        "dataUrlTemplate": "/api/map/no2/grid/{season}/{year}.json",
        "bounds": [-1.0, 4.0, 1.0, 6.0],
        "layerName": "no2_population_grid",
        "valueField": "log10_pixel_exposure",
        "no2Column": {"min": 1.0e15, "max": 2.0e15},
        "populationCount": {"min": 1000, "max": 5000},
        "pixelExposure": {"min": 1.0e18, "max": 1.0e19},
        "log10PixelExposure": {"min": 18.0, "max": 19.0},
        "displayLog10PixelExposure": {"min": 18.1, "max": 18.9, "p02": 18.1, "p98": 18.9},
        "displayRangesBySeasonYear": {
            "Annual": {
                "2024": {
                    "log10PixelExposure": {"min": 18.1, "max": 18.9, "p02": 18.1, "p98": 18.9},
                }
            }
        },
        "displayQuantiles": {"field": "log10_pixel_exposure", "lower": 0.02, "upper": 0.98},
        "visualDensityThresholdPeoplePerKm2": 0.0,
        "visualPixelExposureMin": 0.0,
        "visualPixelExposureThreshold": {
            "field": "pixel_exposure",
            "minExclusive": 0.0,
        },
        "featureCounts": {"Annual:2024": 2},
        "units": {
            "no2Column": "molec cm-2",
            "populationCount": "people",
            "pixelExposure": "molec cm-2 people",
            "log10PixelExposure": "log10(molec cm-2 people)",
            "npwei": "normalized 0-100 index",
        },
        "generatedAt": "2026-01-01T00:00:00+00:00",
    }


def sample_grid_geojson() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "season": "Annual",
                    "year": 2024,
                    "no2_column_molec_cm2": 1.0e15,
                    "population_count": 10000,
                    "pixel_exposure": 1.0e19,
                    "log10_pixel_exposure": 19.0,
                    "npwei": 100,
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[-1.0, 4.0], [1.0, 4.0], [1.0, 6.0], [-1.0, 6.0], [-1.0, 4.0]]],
                },
            }
        ],
    }


class patched_map_tile_cache:
    def __enter__(self) -> Path:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.patches = [
            patch("app.map_tiles.MAP_TILE_ROOT", self.root),
            patch("app.map_tiles.MAP_TILE_METADATA", self.root / "metadata.json"),
        ]
        for item in self.patches:
            item.start()
        clear_map_tile_cache()
        return self.root

    def __exit__(self, exc_type, exc, traceback) -> None:
        clear_map_tile_cache()
        for item in reversed(self.patches):
            item.stop()
        self.temp_dir.cleanup()


class patched_no2_grid_cache:
    def __enter__(self) -> Path:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.patches = [
            patch("app.grid_map.NO2_GRID_ROOT", self.root),
            patch("app.grid_map.NO2_GRID_METADATA", self.root / "metadata.json"),
        ]
        for item in self.patches:
            item.start()
        clear_no2_grid_cache()
        return self.root

    def __exit__(self, exc_type, exc, traceback) -> None:
        clear_no2_grid_cache()
        for item in reversed(self.patches):
            item.stop()
        self.temp_dir.cleanup()


if __name__ == "__main__":
    unittest.main()
