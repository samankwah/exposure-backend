from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.dataset import normalize_scores  # noqa: E402
from scripts.build_grid_map_cache import (  # noqa: E402
    DEFAULT_BOUNDARY_GEOJSON,
    DEFAULT_OUT_ROOT,
    GRID_DATA_URL_TEMPLATE,
    GRID_LAYER_NAME,
    GRID_VALUE_FIELD,
    NO2_UNITS,
    POPULATION_SOURCE,
    load_boundary,
)

NUMERIC_RANGE_FIELDS = {
    "no2Column": "no2_column_molec_cm2",
    "populationCount": "population_count",
    "pixelExposure": "pixel_exposure",
    "log10PixelExposure": "log10_pixel_exposure",
}


def filter_grid_cache(out_root: Path, boundary_geojson: Path) -> dict[str, Any]:
    from shapely.geometry import Point
    from shapely.prepared import prep

    metadata_path = out_root / "metadata.json"
    if not metadata_path.exists():
        raise FileNotFoundError(f"Grid metadata not found: {metadata_path}")

    previous_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    boundary = prep(load_boundary(boundary_geojson))
    temp_root = out_root.with_name(f"{out_root.name}.boundary-tmp")
    if temp_root.exists():
        shutil.rmtree(temp_root)
    temp_root.mkdir(parents=True, exist_ok=True)

    rows_for_metadata: list[dict[str, Any]] = []
    feature_counts: dict[str, int] = {}

    for source_path in sorted(out_root.glob("*/*.json")):
        season = source_path.parent.name
        year = int(source_path.stem)
        payload = json.loads(source_path.read_text(encoding="utf-8"))
        features = []

        for feature in payload.get("features", []):
            properties = feature.get("properties") or {}
            lon = properties.get("lon")
            lat = properties.get("lat")
            if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
                continue
            if not boundary.covers(Point(float(lon), float(lat))):
                continue
            features.append(feature)

        renormalize_npwei(features)
        feature_counts[f"{season}:{year}"] = len(features)
        rows_for_metadata.extend(metadata_rows(features))

        write_json(
            temp_root / season / source_path.name,
            {
                "type": "FeatureCollection",
                "features": features,
            },
        )

    if not rows_for_metadata:
        raise ValueError("Boundary filter removed every cached grid cell")

    metadata = build_metadata(previous_metadata, rows_for_metadata, feature_counts, boundary_geojson)
    write_json(temp_root / "metadata.json", metadata, indent=2)

    for item in out_root.iterdir():
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
    for item in temp_root.iterdir():
        shutil.move(str(item), str(out_root / item.name))
    temp_root.rmdir()
    return metadata


def renormalize_npwei(features: list[dict[str, Any]]) -> None:
    log_values = {
        str(index): float(feature["properties"]["log10_pixel_exposure"])
        for index, feature in enumerate(features)
        if is_finite_number(feature.get("properties", {}).get("log10_pixel_exposure"))
    }
    scores = normalize_scores(log_values)

    for index, feature in enumerate(features):
        score = scores.get(str(index))
        if score is not None:
            feature["properties"]["npwei"] = score


def metadata_rows(features: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for feature in features:
        properties = feature.get("properties") or {}
        bounds = geometry_bounds(feature.get("geometry") or {})
        if bounds is None:
            continue
        rows.append({**properties, "west": bounds[0], "south": bounds[1], "east": bounds[2], "north": bounds[3]})
    return rows


def build_metadata(
    previous_metadata: Mapping[str, Any],
    rows: list[dict[str, Any]],
    feature_counts: Mapping[str, int],
    boundary_geojson: Path,
) -> dict[str, Any]:
    non_empty_counts = {key: count for key, count in feature_counts.items() if count > 0}
    seasons_by_row = {str(row["season"]) for row in rows}
    years_by_row = {int(row["year"]) for row in rows}

    return {
        "availableYears": sorted(years_by_row),
        "requestedYears": previous_metadata.get("requestedYears", sorted(years_by_row)),
        "availableSeasons": [
            season
            for season in previous_metadata.get("availableSeasons", sorted(seasons_by_row))
            if season in seasons_by_row
        ],
        "dataUrlTemplate": previous_metadata.get("dataUrlTemplate", GRID_DATA_URL_TEMPLATE),
        "bounds": [
            min(float(row["west"]) for row in rows),
            min(float(row["south"]) for row in rows),
            max(float(row["east"]) for row in rows),
            max(float(row["north"]) for row in rows),
        ],
        "layerName": previous_metadata.get("layerName", GRID_LAYER_NAME),
        "valueField": previous_metadata.get("valueField", GRID_VALUE_FIELD),
        **{metadata_key: numeric_range(rows, row_key) for metadata_key, row_key in NUMERIC_RANGE_FIELDS.items()},
        "units": previous_metadata.get(
            "units",
            {
                "no2Column": NO2_UNITS,
                "populationCount": "people",
                "pixelExposure": "molec cm-2 people",
                "log10PixelExposure": "log10(molec cm-2 people)",
                "npwei": "normalized 0-100 index",
            },
        ),
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "populationSource": previous_metadata.get("populationSource", POPULATION_SOURCE),
        "populationRaster": previous_metadata.get("populationRaster", "gpw-v4-population-count_2020.tif"),
        "boundaryGeojson": str(boundary_geojson),
        "minimumPopulationPerSourceCell": previous_metadata.get("minimumPopulationPerSourceCell", 0.0),
        "featureCounts": dict(sorted(non_empty_counts.items())),
        "formula": previous_metadata.get("formula", "PWE = NO2 column x population count per NO2 grid cell"),
    }


def geometry_bounds(geometry: Mapping[str, Any]) -> tuple[float, float, float, float] | None:
    bounds = [float("inf"), float("inf"), float("-inf"), float("-inf")]
    scan_coordinates(geometry.get("coordinates"), bounds)
    if any(not is_finite_number(value) for value in bounds):
        return None
    return (bounds[0], bounds[1], bounds[2], bounds[3])


def scan_coordinates(coordinates: Any, bounds: list[float]) -> None:
    if not isinstance(coordinates, list) or not coordinates:
        return
    if len(coordinates) >= 2 and isinstance(coordinates[0], (int, float)) and isinstance(coordinates[1], (int, float)):
        lon = float(coordinates[0])
        lat = float(coordinates[1])
        bounds[0] = min(bounds[0], lon)
        bounds[1] = min(bounds[1], lat)
        bounds[2] = max(bounds[2], lon)
        bounds[3] = max(bounds[3], lat)
        return
    for child in coordinates:
        scan_coordinates(child, bounds)


def numeric_range(rows: Iterable[Mapping[str, Any]], field: str) -> dict[str, float]:
    values = [float(row[field]) for row in rows if is_finite_number(row.get(field))]
    if not values:
        raise ValueError(f"No finite values are available for {field}")
    return {"min": min(values), "max": max(values)}


def is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and value == value and value not in {float("inf"), float("-inf")}


def write_json(path: Path, payload: Mapping[str, Any], indent: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        if indent is None:
            json.dump(payload, handle, allow_nan=False, separators=(",", ":"))
        else:
            json.dump(payload, handle, allow_nan=False, indent=indent)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clip cached NO2 population grid JSON to a boundary GeoJSON.")
    parser.add_argument("--out-root", default=DEFAULT_OUT_ROOT, type=Path, help="Grid cache root to filter.")
    parser.add_argument("--boundary-geojson", default=DEFAULT_BOUNDARY_GEOJSON, type=Path, help="Boundary GeoJSON.")
    args = parser.parse_args()

    metadata = filter_grid_cache(out_root=args.out_root, boundary_geojson=args.boundary_geojson)
    print(
        "Filtered NO2 population grid cache to "
        f"{args.boundary_geojson} with {metadata['featureCounts']} features"
    )


if __name__ == "__main__":
    main()
