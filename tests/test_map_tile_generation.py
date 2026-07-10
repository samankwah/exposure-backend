import importlib.util
import tempfile
import unittest
from pathlib import Path

from scripts.build_map_tiles_from_grid_cache import build_map_tiles_from_grid_cache, write_json


class MapTileGenerationTests(unittest.TestCase):
    @unittest.skipUnless(
        all(importlib.util.find_spec(module) for module in ("mercantile", "mapbox_vector_tile")),
        "vector tile dependencies are not installed",
    )
    def test_build_map_tiles_from_grid_cache_includes_positive_low_density_pwe_cells(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            grid_root = root / "map_grid" / "no2"
            out_root = root / "map_tiles" / "no2"
            for season, log_value in {"Annual": 19.0, "DJF": 20.0, "JJA": 18.0}.items():
                write_json(grid_root / season / "2024.json", sample_grid_geojson(season=season, log_exposure=log_value))

            metadata = build_map_tiles_from_grid_cache(
                grid_root=grid_root,
                out_root=out_root,
                tile_min_zoom=4,
                tile_max_zoom=4,
            )
            tile_files = list(out_root.rglob("*.mvt"))
            tile_count = len(tile_files)
            first_tile_size = tile_files[0].stat().st_size if tile_files else 0

        self.assertEqual(metadata["availableYears"], [2024])
        self.assertEqual(metadata["availableSeasons"], ["Annual", "DJF", "JJA"])
        self.assertEqual(metadata["tileUrlTemplate"], "/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt")
        self.assertEqual(metadata["featureCounts"], {"Annual:2024": 2, "DJF:2024": 2, "JJA:2024": 2})
        self.assertEqual(metadata["valueField"], "log10_pixel_exposure")
        self.assertEqual(metadata["layerName"], "no2_pixels")
        self.assertEqual(metadata["log10PixelExposure"], {"min": 18.0, "max": 20.0})
        self.assertEqual(metadata["rangesBySeasonYear"]["Annual"]["2024"]["log10PixelExposure"], {"min": 19.0, "max": 19.0})
        self.assertEqual(metadata["rangesBySeasonYear"]["DJF"]["2024"]["log10PixelExposure"], {"min": 19.0, "max": 20.0})
        self.assertEqual(metadata["rangesBySeasonYear"]["JJA"]["2024"]["log10PixelExposure"], {"min": 18.0, "max": 19.0})
        self.assertEqual(metadata["visualDensityThresholdPeoplePerKm2"], 0.0)
        self.assertEqual(metadata["visualPixelExposureThreshold"], {"field": "pixel_exposure", "minExclusive": 0.0})
        self.assertEqual(metadata["displayQuantiles"], {"field": "log10_pixel_exposure", "lower": 0.02, "upper": 0.98})
        self.assertAlmostEqual(
            metadata["displayRangesBySeasonYear"]["DJF"]["2024"]["log10PixelExposure"]["p02"],
            19.02,
        )
        self.assertAlmostEqual(
            metadata["displayRangesBySeasonYear"]["DJF"]["2024"]["log10PixelExposure"]["p98"],
            19.98,
        )
        self.assertGreater(tile_count, 0)
        self.assertGreater(first_tile_size, 0)


def sample_grid_geojson(season: str = "Annual", log_exposure: float = 19.0) -> dict:
    high_density_feature = {
        "type": "Feature",
        "properties": {
            "lon": -0.95,
            "lat": 4.05,
            "season": season,
            "year": 2024,
            "no2_column_molec_cm2": 1.0e15,
            "population_count": 10_000,
            "density_people_per_km2": 80,
            "pixel_exposure": 10 ** log_exposure,
            "log10_pixel_exposure": log_exposure,
            "npwei": 100,
        },
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[-1.0, 4.0], [-0.9, 4.0], [-0.9, 4.1], [-1.0, 4.1], [-1.0, 4.0]]],
        },
    }
    low_density_feature = {
        "type": "Feature",
        "properties": {
            "lon": -0.75,
            "lat": 4.05,
            "season": season,
            "year": 2024,
            "no2_column_molec_cm2": 1.0e15,
            "population_count": 10_000,
            "density_people_per_km2": 10,
            "pixel_exposure": 1.0e19,
            "log10_pixel_exposure": 19.0,
            "npwei": 100,
        },
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[-0.8, 4.0], [-0.7, 4.0], [-0.7, 4.1], [-0.8, 4.1], [-0.8, 4.0]]],
        },
    }
    return {"type": "FeatureCollection", "features": [high_density_feature, low_density_feature]}


if __name__ == "__main__":
    unittest.main()
