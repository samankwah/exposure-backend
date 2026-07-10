import json
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.build_raw_dataset import (
    No2File,
    build_raw_dataset,
    coverage_metadata,
    filter_no2_files_for_years,
    parse_no2_monthly_filename,
    season_keys_for_month,
)
from scripts.generate_dataset import DATASET_FILENAMES, generate_dataset, validate_dataset_cache


class RawDatasetEtlTests(unittest.TestCase):
    def test_parse_haq_monthly_filename_extracts_year_and_month(self):
        year, month = parse_no2_monthly_filename("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_022026.nc4")

        self.assertEqual(year, 2026)
        self.assertEqual(month, 2)

    def test_coverage_metadata_marks_partial_2026(self):
        files = [
            No2File(Path(f"HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_{month:02d}{year}.nc4"), year, month)
            for year in range(2019, 2026)
            for month in range(1, 13)
        ]
        files.extend(
            [
                No2File(Path("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_012026.nc4"), 2026, 1),
                No2File(Path("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_022026.nc4"), 2026, 2),
            ]
        )

        metadata = coverage_metadata(files)

        self.assertEqual(metadata["years_covered"], [2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026])
        self.assertEqual(metadata["partial_years"], {"2026": {"months": [1, 2], "expected_months": 12, "observed_months": 2}})

    def test_year_filter_excludes_2019_and_partial_2026_from_coverage(self):
        files = [
            No2File(Path(f"HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_{month:02d}{year}.nc4"), year, month)
            for year in range(2019, 2026)
            for month in range(1, 13)
        ]
        files.extend(
            [
                No2File(Path("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_012026.nc4"), 2026, 1),
                No2File(Path("HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_022026.nc4"), 2026, 2),
            ]
        )

        filtered = filter_no2_files_for_years(files, [2020, 2021, 2022, 2023, 2024, 2025])
        metadata = coverage_metadata(filtered, [2020, 2021, 2022, 2023, 2024, 2025])

        self.assertEqual(metadata["years_covered"], [2020, 2021, 2022, 2023, 2024, 2025])
        self.assertEqual(metadata["partial_years"], {})
        self.assertNotIn("2019", metadata["months_by_year"])
        self.assertNotIn("2026", metadata["months_by_year"])

    def test_generate_dataset_builds_tiles_from_grid_cache_by_default(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            backend_cache_dir = root / "backend_cache"
            no2_dir = root / "no2"
            population_tif = root / "population.tif"
            city_polygons = root / "cities.geojson"
            country_polygons = root / "countries.geojson"
            no2_dir.mkdir()
            population_tif.write_bytes(b"population")
            city_polygons.write_text("{}", encoding="utf-8")
            country_polygons.write_text("{}", encoding="utf-8")

            def fake_build_raw_dataset(**kwargs):
                write_minimal_dataset_cache(kwargs["out_dir"])
                self.assertFalse(kwargs["build_map_tiles"])
                return {"map_tile_metadata": None}

            def fake_build_grid_map_cache(**kwargs):
                grid_root = kwargs["out_root"]
                write_json(
                    grid_root / "metadata.json",
                    {
                        "availableYears": [2024],
                        "availableSeasons": ["Annual", "DJF", "JJA"],
                        "dataUrlTemplate": "/api/map/no2/grid/{season}/{year}.json",
                    },
                )
                write_json(grid_root / "Annual" / "2024.json", {"type": "FeatureCollection", "features": []})
                return {"featureCounts": {"Annual:2024": 1}}

            def fake_build_map_tiles_from_grid_cache(**kwargs):
                self.assertEqual(kwargs["grid_root"].name, "no2")
                out_root = kwargs["out_root"]
                write_json(
                    out_root / "metadata.json",
                    {
                        "availableYears": [2024],
                        "availableSeasons": ["Annual", "DJF", "JJA"],
                        "tileUrlTemplate": "/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt",
                        "layerName": "no2_pixels",
                        "valueField": "log10_pixel_exposure",
                        "generatedAt": "2026-01-01T00:00:00+00:00",
                    },
                )
                tile_path = out_root / "Annual" / "2024" / "4" / "8" / "7.mvt"
                tile_path.parent.mkdir(parents=True, exist_ok=True)
                tile_path.write_bytes(b"mvt")
                return {"featureCounts": {"Annual:2024": 1}}

            with (
                patch("scripts.generate_dataset.build_raw_dataset", side_effect=fake_build_raw_dataset),
                patch("scripts.generate_dataset.build_grid_map_cache", side_effect=fake_build_grid_map_cache),
                patch("scripts.generate_dataset.build_map_tiles_from_grid_cache", side_effect=fake_build_map_tiles_from_grid_cache),
            ):
                report = generate_dataset(
                    no2_dir=no2_dir,
                    population_tif=population_tif,
                    city_polygons=city_polygons,
                    country_polygons=country_polygons,
                    backend_cache_dir=backend_cache_dir,
                    frontend_web_data_dir=None,
                    years=[2024],
                    tile_min_zoom=4,
                    tile_max_zoom=4,
                )

            self.assertEqual(report["map_tiles_source"], "map_grid_cache")
            self.assertTrue((backend_cache_dir / "map_tiles" / "no2" / "metadata.json").exists())
            self.assertTrue((backend_cache_dir / "map_grid" / "no2" / "metadata.json").exists())

    def test_djf_season_year_uses_previous_december(self):
        self.assertEqual(season_keys_for_month(2023, 12), ((2023, "Annual"), (2024, "DJF")))
        self.assertEqual(season_keys_for_month(2024, 1), ((2024, "Annual"), (2024, "DJF")))
        self.assertEqual(season_keys_for_month(2024, 6), ((2024, "Annual"), (2024, "JJA")))

    @unittest.skipUnless(
        all(
            importlib.util.find_spec(module)
            for module in ("numpy", "xarray", "h5netcdf", "rasterio", "shapely", "pyproj", "mercantile", "mapbox_vector_tile")
        ),
        "raw NetCDF/vector tile ETL dependencies are not installed",
    )
    def test_build_raw_dataset_generates_full_cache_from_small_fixture(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            no2_dir = root / "no2"
            no2_dir.mkdir()
            population_tif = root / "population.tif"
            city_polygons = root / "cities.geojson"
            country_polygons = root / "countries.geojson"
            out_dir = root / "cache"

            write_no2_fixture(no2_dir / "HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_012024.nc4", 1.0e15)
            write_no2_fixture(no2_dir / "HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_022024.nc4", 1.5e15)
            write_no2_fixture(no2_dir / "HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_062024.nc4", 2.0e15)
            write_population_fixture(population_tif)
            write_city_polygon_fixture(city_polygons)
            write_country_polygon_fixture(country_polygons)

            result = build_raw_dataset(
                no2_dir=no2_dir,
                population_tif=population_tif,
                city_polygons=city_polygons,
                country_polygons=country_polygons,
                out_dir=out_dir,
                tile_min_zoom=4,
                tile_max_zoom=4,
            )

            validation = validate_dataset_cache(out_dir)
            metadata = result["map_tile_metadata"]
            tile_files = list((out_dir / "map_tiles" / "no2").rglob("*.mvt"))
            tile_count = len(tile_files)
            first_tile_size = tile_files[0].stat().st_size if tile_files else 0

            country_pwe = json.loads((out_dir / "country_pwe.json").read_text(encoding="utf-8"))
            cities_pwe = json.loads((out_dir / "cities_pwe.json").read_text(encoding="utf-8"))
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            output_files_exist = all((out_dir / filename).exists() for filename in DATASET_FILENAMES)

        self.assertTrue(output_files_exist)
        self.assertIn("Fixture Country", country_pwe)
        self.assertIn("Fixture City", cities_pwe)
        for season in ("Annual", "DJF", "JJA"):
            self.assertIsInstance(country_pwe["Fixture Country"][season], float)
            self.assertIsInstance(cities_pwe["Fixture City"][f"{season}_pwe"], float)
        self.assertEqual(summary["years_covered"], [2024])
        self.assertEqual(summary["partial_years"]["2024"]["observed_months"], 3)
        self.assertEqual(summary["no2_units"], "molec cm-2")
        self.assertIn("formula", summary)
        self.assertIn("npwei_formula", summary)
        self.assertIn("generated_at", summary)
        self.assertIn("source_metadata", summary)
        self.assertEqual(validation["countries"], 1)
        self.assertEqual(validation["cities"], 1)
        self.assertEqual(metadata["availableYears"], [2024])
        self.assertEqual(metadata["availableSeasons"], ["Annual", "DJF", "JJA"])
        self.assertEqual(metadata["valueField"], "log10_pixel_exposure")
        self.assertEqual(metadata["units"]["no2Column"], "molec cm-2")
        self.assertIn("rangesBySeasonYear", metadata)
        self.assertIn("displayRangesBySeasonYear", metadata)
        self.assertIn("2024", metadata["rangesBySeasonYear"]["DJF"])
        self.assertIn("2024", metadata["displayRangesBySeasonYear"]["DJF"])
        self.assertIn("Dec(previous year)", metadata["seasonYearDefinition"])
        self.assertEqual(metadata["urbanThresholdPeoplePerKm2"], 50.0)
        self.assertEqual(metadata["visualDensityThresholdPeoplePerKm2"], 0.0)
        self.assertEqual(metadata["featureCounts"]["Annual:2024"], 16)
        self.assertGreater(tile_count, 0)
        self.assertGreater(first_tile_size, 0)


def write_no2_fixture(path: Path, value: float) -> None:
    import numpy as np
    import xarray as xr

    lat = np.asarray([0.0, 0.1, 0.2, 0.3, 0.4], dtype="float64")
    lon = np.asarray([0.0, 0.1, 0.2, 0.3, 0.4], dtype="float64")
    values = np.full((lat.size, lon.size), value, dtype="float64")
    dataset = xr.Dataset(
        {
            "Tropospheric_NO2": (("lat", "lon"), values),
            "Number_obs": (("lat", "lon"), np.ones_like(values)),
            "Latitude": (("lat",), lat),
            "Longitude": (("lon",), lon),
        }
    )
    dataset.to_netcdf(path, engine="h5netcdf")


def write_population_fixture(path: Path) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    values = np.full((4, 4), 10_000, dtype="float32")
    values[0, 0] = 100
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=values.shape[0],
        width=values.shape[1],
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(0.0, 0.4, 0.1, 0.1),
        nodata=0,
    ) as dataset:
        dataset.write(values, 1)


def write_city_polygon_fixture(path: Path) -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"city": "Fixture City", "country": "Fixture Country"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [0.0, 0.0],
                            [0.4, 0.0],
                            [0.4, 0.4],
                            [0.0, 0.4],
                            [0.0, 0.0],
                        ]
                    ],
                },
            }
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def write_country_polygon_fixture(path: Path) -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"country": "Fixture Country"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [0.0, 0.0],
                            [0.4, 0.0],
                            [0.4, 0.4],
                            [0.0, 0.4],
                            [0.0, 0.0],
                        ]
                    ],
                },
            }
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def write_minimal_dataset_cache(out_dir: Path) -> None:
    write_json(
        out_dir / "country_pwe.json",
        {"Fixture Country": {"Annual": 1.0, "DJF": 1.0, "JJA": 1.0, "urban_population_millions": 1.0}},
    )
    write_json(
        out_dir / "cities_pwe.json",
        {"Fixture City": {"Annual_pwe": 1.0, "DJF_pwe": 1.0, "JJA_pwe": 1.0, "urban_pop": 1.0}},
    )
    write_json(out_dir / "health_impact.json", {"Annual": {}, "DJF": {}, "JJA": {}})
    write_json(
        out_dir / "summary.json",
        {
            "years_covered": [2024],
            "months_by_year": {"2024": [1]},
            "partial_years": {},
            "formula": "fixture",
            "npwei_formula": "fixture",
            "normalization_scope": "fixture",
            "no2_units": "molec cm-2",
            "generated_at": "2026-01-01T00:00:00+00:00",
            "source_metadata": {},
        },
    )
    write_json(out_dir / "seasonal_trend.json", {"2024": {"Annual": 1.0, "DJF": 1.0, "JJA": 1.0}})


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
