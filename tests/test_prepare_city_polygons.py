import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.prepare_city_polygons import city_name, load_city_names_by_id, prepare_city_polygons


class PrepareCityPolygonsTests(unittest.TestCase):
    def test_city_name_falls_back_to_urban_centre_id(self):
        self.assertEqual(city_name({"ID_UC_G0": 12345}, None), "Urban Centre 12345")

    def test_city_name_uses_ucdb_attribute_join(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "ucdb.gpkg"
            connection = sqlite3.connect(path)
            try:
                connection.execute(
                    "CREATE TABLE general_characteristics (ID_UC_G0 INTEGER, GC_UCN_MAI_2025 TEXT, GC_UCN_LIS_2025 TEXT)"
                )
                connection.execute("INSERT INTO general_characteristics VALUES (12345, 'Lagos', 'Lagos')")
                connection.commit()
            finally:
                connection.close()

            names = load_city_names_by_id(path)

        self.assertEqual(names, {"12345": "Lagos"})
        self.assertEqual(city_name({"ID_UC_G0": 12345}, None, names), "Lagos")

    @unittest.skipUnless(
        all(importlib.util.find_spec(module) for module in ("shapefile", "shapely", "pyproj")),
        "city polygon prep dependencies are not installed",
    )
    def test_prepare_city_polygons_filters_to_countries_and_reprojects_to_wgs84(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            shapefile_path = root / "urban_centres.shp"
            country_polygons = root / "countries.geojson"
            out = root / "cities.geojson"

            write_country_fixture(country_polygons)
            write_projected_urban_centres_fixture(shapefile_path)

            report = prepare_city_polygons(
                urban_centres_shp=shapefile_path,
                country_polygons=country_polygons,
                out=out,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))

        self.assertEqual(report["features"], 1)
        self.assertEqual(payload["type"], "FeatureCollection")
        self.assertEqual(len(payload["features"]), 1)
        feature = payload["features"][0]
        self.assertEqual(feature["properties"], {"city": "Fixture City", "country": "Fixture Country"})
        self.assertEqual(feature["geometry"]["type"], "Polygon")

        lon_values = [point[0] for point in feature["geometry"]["coordinates"][0]]
        lat_values = [point[1] for point in feature["geometry"]["coordinates"][0]]
        self.assertGreaterEqual(min(lon_values), 0.1)
        self.assertLessEqual(max(lon_values), 0.5)
        self.assertGreaterEqual(min(lat_values), 0.1)
        self.assertLessEqual(max(lat_values), 0.5)

    @unittest.skipUnless(
        all(importlib.util.find_spec(module) for module in ("shapefile", "shapely", "pyproj")),
        "city polygon prep dependencies are not installed",
    )
    def test_prepare_city_polygons_matches_ucdb_names_by_centroid_when_ids_differ(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            shapefile_path = root / "urban_centres.shp"
            attributes_path = root / "ucdb.gpkg"
            country_polygons = root / "countries.geojson"
            out = root / "cities.geojson"

            write_country_fixture(country_polygons)
            write_projected_urban_centres_without_names_fixture(shapefile_path)
            write_ucdb_centroid_fixture(attributes_path)

            prepare_city_polygons(
                urban_centres_shp=shapefile_path,
                urban_centres_attributes=attributes_path,
                country_polygons=country_polygons,
                out=out,
            )
            payload = json.loads(out.read_text(encoding="utf-8"))

        self.assertEqual(payload["features"][0]["properties"]["city"], "Lagos")


def write_country_fixture(path: Path) -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": "Fixture Country"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [0.0, 0.0],
                            [1.0, 0.0],
                            [1.0, 1.0],
                            [0.0, 1.0],
                            [0.0, 0.0],
                        ]
                    ],
                },
            }
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def write_projected_urban_centres_fixture(path: Path) -> None:
    import shapefile
    from pyproj import CRS, Transformer

    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)

    def project_ring(ring):
        return [transformer.transform(lon, lat) for lon, lat in ring]

    with shapefile.Writer(str(path), shapeType=shapefile.POLYGON) as writer:
        writer.field("UC_NM_MN", "C", size=80)
        writer.poly(
            [
                project_ring(
                    [
                        [0.1, 0.1],
                        [0.1, 0.5],
                        [0.5, 0.5],
                        [0.5, 0.1],
                        [0.1, 0.1],
                    ]
                )
            ]
        )
        writer.record("Fixture City")

        writer.poly(
            [
                project_ring(
                    [
                        [3.0, 3.0],
                        [3.0, 3.5],
                        [3.5, 3.5],
                        [3.5, 3.0],
                        [3.0, 3.0],
                    ]
                )
            ]
        )
        writer.record("Outside City")

    path.with_suffix(".prj").write_text(CRS.from_epsg(3857).to_wkt(), encoding="utf-8")


def write_projected_urban_centres_without_names_fixture(path: Path) -> None:
    import shapefile
    from pyproj import CRS, Transformer

    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    centroid_x, centroid_y = transformer.transform(0.3, 0.3)

    def project_ring(ring):
        return [transformer.transform(lon, lat) for lon, lat in ring]

    with shapefile.Writer(str(path), shapeType=shapefile.POLYGON) as writer:
        writer.field("ID_UC_G0", "N", decimal=0)
        writer.field("PWCentr_X", "N", decimal=6)
        writer.field("PWCentr_Y", "N", decimal=6)
        writer.poly(
            [
                project_ring(
                    [
                        [0.1, 0.1],
                        [0.1, 0.5],
                        [0.5, 0.5],
                        [0.5, 0.1],
                        [0.1, 0.1],
                    ]
                )
            ]
        )
        writer.record(1, centroid_x, centroid_y)

    path.with_suffix(".prj").write_text(CRS.from_epsg(3857).to_wkt(), encoding="utf-8")


def write_ucdb_centroid_fixture(path: Path) -> None:
    from pyproj import Transformer

    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    centroid_x, centroid_y = transformer.transform(0.3, 0.3)
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "CREATE TABLE general_characteristics (ID_UC_G0 INTEGER, GC_UCN_MAI_2025 TEXT, GC_UCN_LIS_2025 TEXT)"
        )
        connection.execute(
            "CREATE TABLE UC_centroids (ID_UC_G0 INTEGER, GC_UCC_LON_2025 REAL, GC_UCC_LAT_2025 REAL)"
        )
        connection.execute("INSERT INTO general_characteristics VALUES (999, 'Lagos', 'Lagos')")
        connection.execute("INSERT INTO UC_centroids VALUES (999, ?, ?)", (centroid_x, centroid_y))
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    unittest.main()
