from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from pyproj import CRS, Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform as transform_geometry
from shapely.prepared import prep

CITY_NAME_FIELDS = (
    "UC_NM_MN",
    "UC_NM_LST",
    "UC_NM",
    "UC_NAME",
    "CITY_NAME",
    "CITY",
    "NAME",
    "Name",
    "name",
    "city",
    "urban_area",
)
CITY_ID_FIELDS = ("ID_UC_G0", "ID_HDC_G0", "ID")
CITY_ATTRIBUTE_NAME_FIELDS = (
    "GC_UCN_MAI_2025",
    "GC_UCN_LIS_2025",
    "GC_UCN_MAI_2020",
    "GC_UCN_LIS_2020",
) + CITY_NAME_FIELDS
CITY_SOURCE_X_FIELDS = ("PWCentr_X", "PWCent_X", "centroid_x", "CENTROID_X", "x", "X")
CITY_SOURCE_Y_FIELDS = ("PWCentr_Y", "PWCent_Y", "centroid_y", "CENTROID_Y", "y", "Y")
UCDB_CENTROID_TABLE = "UC_centroids"
UCDB_CENTROID_X_FIELDS = ("GC_UCC_LON_2025", "GC_UCC_LON_2020", "PWCentr_X", "x", "X")
UCDB_CENTROID_Y_FIELDS = ("GC_UCC_LAT_2025", "GC_UCC_LAT_2020", "PWCentr_Y", "y", "Y")
DEFAULT_CITY_NAME_MATCH_MAX_DISTANCE_METERS = 100_000.0
COUNTRY_NAME_FIELDS = ("name", "Name", "NAME", "country", "Country", "COUNTRY", "adm0_name", "ADM0_NAME")
POLYGON_TYPES = {"Polygon", "MultiPolygon"}
DEFAULT_COUNTRY_POLYGONS = Path(__file__).resolve().parents[2] / "exposure-frontend" / "src" / "data" / "westAfricaBoundary.json"


@dataclass(frozen=True)
class CityNameCandidate:
    identifier: str
    name: str
    x: float | None = None
    y: float | None = None


@dataclass(frozen=True)
class CityNameMatch:
    identifier: str | None
    name: str
    distance_meters: float | None = None


@dataclass(frozen=True)
class CityNameLookup:
    by_id: Mapping[str, str]
    candidates: tuple[CityNameCandidate, ...]
    max_distance_meters: float = DEFAULT_CITY_NAME_MATCH_MAX_DISTANCE_METERS

    def match(self, properties: Mapping[str, Any]) -> CityNameMatch | None:
        x = first_numeric_property(properties, CITY_SOURCE_X_FIELDS)
        y = first_numeric_property(properties, CITY_SOURCE_Y_FIELDS)
        if x is not None and y is not None and self.candidates:
            best_candidate: CityNameCandidate | None = None
            best_distance_squared = math.inf
            for candidate in self.candidates:
                if candidate.x is None or candidate.y is None:
                    continue
                distance_squared = (candidate.x - x) ** 2 + (candidate.y - y) ** 2
                if distance_squared < best_distance_squared:
                    best_candidate = candidate
                    best_distance_squared = distance_squared

            if best_candidate is not None:
                distance = math.sqrt(best_distance_squared)
                if distance <= self.max_distance_meters:
                    return CityNameMatch(
                        identifier=best_candidate.identifier,
                        name=best_candidate.name,
                        distance_meters=distance,
                    )

        identifier = first_property(properties, CITY_ID_FIELDS)
        if identifier:
            name = self.by_id.get(identifier)
            if name:
                return CityNameMatch(identifier=identifier, name=name)
        return None


def prepare_city_polygons(
    urban_centres_shp: Path,
    country_polygons: Path,
    out: Path,
    city_field: str | None = None,
    source_crs: str | None = None,
    urban_centres_attributes: Path | None = None,
) -> dict[str, Any]:
    city_name_lookup = load_city_name_lookup(urban_centres_attributes) if urban_centres_attributes else None
    city_rows = read_city_shapes_with_names(
        urban_centres_shp,
        city_field=city_field,
        source_crs=source_crs,
        city_names_by_id={},
    )
    countries = load_country_polygons(country_polygons)

    feature_rows = []
    for row in city_rows:
        country_name = country_for_geometry(row["geometry"], countries)
        if country_name is None:
            continue
        match = city_name_lookup.match(row["properties"]) if city_name_lookup else None
        city = match.name if match else row["city"]
        feature_rows.append(
            {
                "city": city,
                "country": country_name,
                "geometry": mapping(row["geometry"]),
                "source_identifier": row.get("source_identifier"),
                "match_identifier": match.identifier if match else row.get("source_identifier"),
                "match_distance_meters": match.distance_meters if match else None,
            }
        )

    if not feature_rows:
        raise ValueError("No urban-centre polygons intersected the supplied country polygons")

    features = build_output_features(feature_rows)
    payload = {
        "type": "FeatureCollection",
        "metadata": {
            "source": str(urban_centres_shp),
            "countryPolygons": str(country_polygons),
            "featureCount": len(features),
            "crs": "EPSG:4326",
        },
        "features": features,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    return {"features": len(features), "out": str(out)}


def build_output_features(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    city_counts = Counter(str(row["city"]) for row in rows)
    duplicate_order = duplicate_label_order(rows)
    used_names: set[str] = set()
    features = []

    for row in rows:
        city = str(row["city"])
        if city_counts[city] > 1 and duplicate_order[id(row)] != 0:
            city = unique_duplicate_city_name(row, used_names)
        used_names.add(city)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "city": city,
                    "country": row["country"],
                },
                "geometry": row["geometry"],
            }
        )
    return features


def duplicate_label_order(rows: list[dict[str, Any]]) -> dict[int, int]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["city"])].append(row)

    order_by_row_id: dict[int, int] = {}
    for grouped_rows in grouped.values():
        if len(grouped_rows) == 1:
            order_by_row_id[id(grouped_rows[0])] = 0
            continue

        ranked = sorted(
            grouped_rows,
            key=lambda row: (
                float("inf") if row.get("match_distance_meters") is None else float(row["match_distance_meters"]),
                str(row.get("country") or ""),
                str(row.get("source_identifier") or ""),
            ),
        )
        for order, row in enumerate(ranked):
            order_by_row_id[id(row)] = order
    return order_by_row_id


def unique_duplicate_city_name(row: Mapping[str, Any], used_names: set[str]) -> str:
    city = str(row["city"])
    country = str(row["country"])
    identifier = row.get("match_identifier") or row.get("source_identifier")
    candidates = [
        f"{city} ({country})",
        f"{city} ({country} {identifier})" if identifier else None,
        f"{city} ({identifier})" if identifier else None,
    ]
    for candidate in candidates:
        if candidate and candidate not in used_names:
            return candidate

    index = 2
    while True:
        candidate = f"{city} ({index})"
        if candidate not in used_names:
            return candidate
        index += 1


def read_city_shapes(urban_centres_shp: Path, city_field: str | None, source_crs: str | None) -> list[dict[str, Any]]:
    return read_city_shapes_with_names(
        urban_centres_shp=urban_centres_shp,
        city_field=city_field,
        source_crs=source_crs,
        city_names_by_id={},
    )


def read_city_shapes_with_names(
    urban_centres_shp: Path,
    city_field: str | None,
    source_crs: str | None,
    city_names_by_id: Mapping[str, str],
) -> list[dict[str, Any]]:
    if not urban_centres_shp.exists() or urban_centres_shp.suffix.lower() != ".shp":
        raise FileNotFoundError(f"Urban-centres shapefile not found: {urban_centres_shp}")

    import shapefile

    reader = shapefile.Reader(str(urban_centres_shp), encoding="utf-8", encodingErrors="replace")
    field_names = [field[0] for field in reader.fields[1:]]
    source_crs_obj = resolve_source_crs(urban_centres_shp, source_crs)
    transformer = Transformer.from_crs(source_crs_obj, "EPSG:4326", always_xy=True)

    rows = []
    bad_geometry_indexes = []
    for index, record in enumerate(reader.iterShapeRecords(), start=1):
        properties = dict(zip(field_names, record.record, strict=False))
        city = city_name(properties, city_field, city_names_by_id)
        if not city:
            continue

        try:
            geometry = shape(record.shape.__geo_interface__)
            geometry = clean_polygon(transform_geometry(transformer.transform, geometry))
        except Exception:  # noqa: BLE001 - shapefile/shapely can raise several parse errors here.
            bad_geometry_indexes.append(index)
            continue

        if geometry is None:
            bad_geometry_indexes.append(index)
            continue
        rows.append(
            {
                "city": city,
                "geometry": geometry,
                "properties": properties,
                "source_identifier": first_property(properties, CITY_ID_FIELDS),
            }
        )

    if bad_geometry_indexes:
        raise ValueError(
            "Urban-centres shapefile has feature(s) without valid polygon geometry: "
            f"{', '.join(map(str, bad_geometry_indexes[:10]))}"
        )
    if not rows:
        raise ValueError("Urban-centres shapefile did not contain any usable polygon features")
    return rows


def load_city_names_by_id(path: Path | None) -> dict[str, str]:
    return dict(load_city_name_lookup(path).by_id)


def load_city_name_lookup(path: Path | None) -> CityNameLookup:
    if path is None:
        return CityNameLookup(by_id={}, candidates=())
    if not path.exists():
        raise FileNotFoundError(f"Urban-centres attributes file not found: {path}")
    if path.suffix.lower() != ".gpkg":
        raise ValueError("Urban-centres attributes must be a GeoPackage (.gpkg)")

    names_by_id: dict[str, str] = {}
    centroid_rows: dict[str, tuple[float | None, float | None]] = {}
    connection = sqlite3.connect(path)
    try:
        table, columns = find_ucdb_name_table(connection)
        id_column = next(column for column in columns if column.upper() == "ID_UC_G0")
        name_columns = [column for column in CITY_ATTRIBUTE_NAME_FIELDS if column in columns]
        if not name_columns:
            raise ValueError(f"Urban-centres attributes table {table} does not contain a known city name column")

        selected_columns = ", ".join(quote_identifier(column) for column in [id_column, *name_columns])
        for record in connection.execute(f"SELECT {selected_columns} FROM {quote_identifier(table)}"):
            identifier = str(record[0]).strip()
            if not identifier:
                continue
            for value in record[1:]:
                if isinstance(value, str) and value.strip():
                    names_by_id[identifier] = value.strip()
                    break
        centroid_rows = load_ucdb_centroids(connection)
    finally:
        connection.close()

    if not names_by_id:
        raise ValueError(f"Urban-centres attributes file did not provide any usable city names: {path}")
    candidates = tuple(
        CityNameCandidate(identifier=identifier, name=name, x=centroid_rows.get(identifier, (None, None))[0], y=centroid_rows.get(identifier, (None, None))[1])
        for identifier, name in names_by_id.items()
    )
    return CityNameLookup(by_id=names_by_id, candidates=candidates)


def load_ucdb_centroids(connection: sqlite3.Connection) -> dict[str, tuple[float | None, float | None]]:
    tables = {table for (table,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if UCDB_CENTROID_TABLE not in tables:
        return {}

    columns = {row[1] for row in connection.execute(f"PRAGMA table_info({quote_identifier(UCDB_CENTROID_TABLE)})")}
    if "ID_UC_G0" not in columns:
        return {}

    x_column = first_available_name(columns, UCDB_CENTROID_X_FIELDS)
    y_column = first_available_name(columns, UCDB_CENTROID_Y_FIELDS)
    if not x_column or not y_column:
        return {}

    selected_columns = ", ".join(quote_identifier(column) for column in ("ID_UC_G0", x_column, y_column))
    rows: dict[str, tuple[float | None, float | None]] = {}
    for identifier, x_value, y_value in connection.execute(f"SELECT {selected_columns} FROM {quote_identifier(UCDB_CENTROID_TABLE)}"):
        key = str(identifier).strip()
        if not key:
            continue
        rows[key] = (finite_float_or_none(x_value), finite_float_or_none(y_value))
    return rows


def find_ucdb_name_table(connection: sqlite3.Connection) -> tuple[str, set[str]]:
    for (table,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        columns = {row[1] for row in connection.execute(f"PRAGMA table_info({quote_identifier(table)})")}
        if "ID_UC_G0" in columns and any(column in columns for column in CITY_ATTRIBUTE_NAME_FIELDS):
            return table, columns
    raise ValueError("Urban-centres attributes GeoPackage does not contain a table with ID_UC_G0 and a known city name column")


def quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def first_available_name(names: Iterable[str], candidates: Iterable[str]) -> str | None:
    names_set = set(names)
    for candidate in candidates:
        if candidate in names_set:
            return candidate
    return None


def resolve_source_crs(shapefile_path: Path, source_crs: str | None) -> CRS:
    if source_crs:
        return CRS.from_user_input(source_crs)

    prj_path = shapefile_path.with_suffix(".prj")
    if prj_path.exists():
        return CRS.from_wkt(prj_path.read_text(encoding="utf-8"))

    return CRS.from_epsg(4326)


def load_country_polygons(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Country polygons GeoJSON not found: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
        raise ValueError("Country polygons must be a GeoJSON FeatureCollection")

    countries = []
    for index, feature in enumerate(payload["features"], start=1):
        properties = feature.get("properties") or {}
        name = first_property(properties, COUNTRY_NAME_FIELDS)
        if not name:
            raise ValueError(f"Country polygon feature {index} is missing a usable country name")
        geometry = clean_polygon(shape(feature.get("geometry")))
        if geometry is None:
            raise ValueError(f"Country polygon feature {index} is not a valid polygon")
        countries.append({"name": name, "geometry": geometry, "prepared": prep(geometry)})

    if not countries:
        raise ValueError("Country polygons GeoJSON did not contain any usable features")
    return countries


def country_for_geometry(geometry: Any, countries: Iterable[Mapping[str, Any]]) -> str | None:
    best_name = None
    best_area = 0.0
    touched_name = None

    for country in countries:
        country_geometry = country["geometry"]
        if not country["prepared"].intersects(geometry):
            continue
        if touched_name is None:
            touched_name = str(country["name"])
        area = geometry.intersection(country_geometry).area
        if area > best_area:
            best_area = area
            best_name = str(country["name"])

    return best_name or touched_name


def clean_polygon(geometry: Any) -> Any | None:
    if geometry is None or geometry.is_empty:
        return None
    if not geometry.is_valid:
        geometry = geometry.buffer(0)
    if geometry.is_empty or geometry.geom_type not in POLYGON_TYPES:
        return None
    return geometry


def first_property(properties: Mapping[str, Any], names: Iterable[str | None]) -> str | None:
    for name in names:
        if not name:
            continue
        value = properties.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            return str(value)
    return None


def first_numeric_property(properties: Mapping[str, Any], names: Iterable[str | None]) -> float | None:
    for name in names:
        if not name:
            continue
        value = finite_float_or_none(properties.get(name))
        if value is not None:
            return value
    return None


def finite_float_or_none(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        numeric_value = float(value)
        return numeric_value if math.isfinite(numeric_value) else None
    if isinstance(value, str) and value.strip():
        try:
            numeric_value = float(value)
        except ValueError:
            return None
        return numeric_value if math.isfinite(numeric_value) else None
    return None


def city_name(properties: Mapping[str, Any], city_field: str | None, city_names_by_id: Mapping[str, str] | None = None) -> str | None:
    if city_field:
        return first_property(properties, (city_field,))

    identifier = first_property(properties, CITY_ID_FIELDS)
    if identifier and city_names_by_id:
        name = city_names_by_id.get(identifier)
        if name:
            return name

    name = first_property(properties, CITY_NAME_FIELDS)
    if name:
        return name

    if identifier:
        return f"Urban Centre {identifier}"
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare West Africa city polygons from GHSL Urban Centres shapefile boundaries.")
    parser.add_argument("--urban-centres-shp", required=True, type=Path, help="Path to the GHSL Urban Centres .shp file.")
    parser.add_argument("--country-polygons", default=DEFAULT_COUNTRY_POLYGONS, type=Path, help="West Africa country polygons GeoJSON.")
    parser.add_argument("--out", required=True, type=Path, help="Output GeoJSON path.")
    parser.add_argument("--city-field", help="Optional shapefile field to use as the city name.")
    parser.add_argument("--urban-centres-attributes", type=Path, help="Optional GHSL UCDB GeoPackage used to join city names by ID_UC_G0.")
    parser.add_argument("--source-crs", help="Optional source CRS override when the shapefile has no .prj file, e.g. EPSG:54009.")
    args = parser.parse_args()

    report = prepare_city_polygons(
        urban_centres_shp=args.urban_centres_shp,
        country_polygons=args.country_polygons,
        out=args.out,
        city_field=args.city_field,
        source_crs=args.source_crs,
        urban_centres_attributes=args.urban_centres_attributes,
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
