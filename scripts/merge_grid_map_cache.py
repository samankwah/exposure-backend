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

from scripts.build_grid_map_cache import (  # noqa: E402
    DISPLAY_QUANTILES,
    GRID_DATA_URL_TEMPLATE,
    GRID_LAYER_NAME,
    GRID_VALUE_FIELD,
    NO2_UNITS,
    POPULATION_SOURCE,
    SEASONS,
    DEFAULT_OUT_ROOT,
    display_ranges_by_season_year,
    numeric_range,
    numeric_ranges_by_season_year,
    quantile_range,
)

RANGE_FIELDS = {
    "no2Column": "no2_column_molec_cm2",
    "populationCount": "population_count",
    "pixelExposure": "pixel_exposure",
    "log10PixelExposure": "log10_pixel_exposure",
}
SEASON_YEAR_DEFINITION = (
    "Annual and JJA use calendar years; DJF is keyed to Jan/Feb year and includes "
    "Dec(previous year), Jan, and Feb."
)


def merge_grid_map_cache(source_roots: Iterable[Path], out_root: Path = DEFAULT_OUT_ROOT) -> dict[str, Any]:
    sources = [source.resolve() for source in source_roots]
    if not sources:
        raise ValueError("At least one source grid cache root is required")

    source_metadatas = [load_optional_json(source / "metadata.json") for source in sources]
    temp_root = out_root.with_name(f"{out_root.name}.merge-tmp")
    if temp_root.exists():
        shutil.rmtree(temp_root)
    temp_root.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    feature_counts: dict[str, int] = {}
    seen_groups: set[str] = set()

    for source in sources:
        if not source.exists():
            raise FileNotFoundError(f"Source grid cache root not found: {source}")
        for season, year, path in iter_grid_files(source):
            group_key = f"{season}:{year}"
            if group_key in seen_groups:
                raise ValueError(f"Duplicate grid cache group: {group_key}")
            seen_groups.add(group_key)

            payload = load_json(path)
            features = payload.get("features")
            if payload.get("type") != "FeatureCollection" or not isinstance(features, list):
                raise ValueError(f"{path} must contain a GeoJSON FeatureCollection")

            rows.extend(metadata_rows(features, fallback_season=season, fallback_year=year))
            feature_counts[group_key] = len(features)
            write_json(temp_root / season / f"{year}.json", {"type": "FeatureCollection", "features": features})

    if not rows:
        raise ValueError("No grid cache features were found in the source roots")

    metadata = build_merged_metadata(source_metadatas, rows, feature_counts)
    write_json(temp_root / "metadata.json", metadata, indent=2)

    if out_root.exists():
        shutil.rmtree(out_root)
    temp_root.rename(out_root)
    return metadata


def iter_grid_files(source: Path) -> Iterable[tuple[str, int, Path]]:
    for season in SEASONS:
        season_dir = source / season
        if not season_dir.exists():
            continue
        for path in sorted(season_dir.glob("*.json")):
            try:
                year = int(path.stem)
            except ValueError:
                continue
            yield season, year, path


def metadata_rows(
    features: Iterable[Mapping[str, Any]],
    *,
    fallback_season: str,
    fallback_year: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for feature in features:
        properties = feature.get("properties")
        geometry = feature.get("geometry")
        if not isinstance(properties, Mapping) or not isinstance(geometry, Mapping):
            continue
        bounds = geometry_bounds(geometry)
        if bounds is None:
            continue

        row = dict(properties)
        row["season"] = normalize_season(row.get("season"), fallback_season)
        row["year"] = normalize_year(row.get("year"), fallback_year)
        rows.append({**row, "west": bounds[0], "south": bounds[1], "east": bounds[2], "north": bounds[3]})
    return rows


def build_merged_metadata(
    source_metadatas: Iterable[Mapping[str, Any] | None],
    rows: list[dict[str, Any]],
    feature_counts: Mapping[str, int],
) -> dict[str, Any]:
    metadatas = [metadata for metadata in source_metadatas if metadata]
    seasons_by_row = {str(row["season"]) for row in rows}
    years_by_row = {int(row["year"]) for row in rows}
    non_empty_counts = {key: count for key, count in feature_counts.items() if count > 0}

    metadata: dict[str, Any] = {
        "availableYears": sorted(years_by_row),
        "requestedYears": sorted(years_by_row),
        "availableSeasons": [season for season in SEASONS if season in seasons_by_row],
        "dataUrlTemplate": metadata_value(metadatas, "dataUrlTemplate", GRID_DATA_URL_TEMPLATE),
        "bounds": [
            min(float(row["west"]) for row in rows),
            min(float(row["south"]) for row in rows),
            max(float(row["east"]) for row in rows),
            max(float(row["north"]) for row in rows),
        ],
        "layerName": metadata_value(metadatas, "layerName", GRID_LAYER_NAME),
        "valueField": metadata_value(metadatas, "valueField", GRID_VALUE_FIELD),
        **{metadata_key: numeric_range(rows, row_key) for metadata_key, row_key in RANGE_FIELDS.items()},
        "rangesBySeasonYear": numeric_ranges_by_season_year(rows),
        "displayLog10PixelExposure": quantile_range(
            rows,
            "log10_pixel_exposure",
            DISPLAY_QUANTILES[0],
            DISPLAY_QUANTILES[1],
        ),
        "displayRangesBySeasonYear": display_ranges_by_season_year(rows),
        "displayQuantiles": {
            "field": "log10_pixel_exposure",
            "lower": DISPLAY_QUANTILES[0],
            "upper": DISPLAY_QUANTILES[1],
        },
        "units": metadata_value(
            metadatas,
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
        "seasonYearDefinition": metadata_value(metadatas, "seasonYearDefinition", SEASON_YEAR_DEFINITION),
        "populationSource": metadata_value(metadatas, "populationSource", POPULATION_SOURCE),
        "populationRaster": metadata_value(metadatas, "populationRaster", "gpw-v4-population-count_2020.tif"),
        "minimumPopulationPerSourceCell": metadata_value(metadatas, "minimumPopulationPerSourceCell", 0.0),
        "visualDensityThresholdPeoplePerKm2": 0.0,
        "visualPixelExposureMin": metadata_value(metadatas, "visualPixelExposureMin", 0.0),
        "visualPixelExposureThreshold": metadata_value(
            metadatas,
            "visualPixelExposureThreshold",
            {
                "field": "pixel_exposure",
                "minExclusive": 0.0,
            },
        ),
        "featureCounts": dict(sorted(non_empty_counts.items())),
        "formula": metadata_value(metadatas, "formula", "PWE = NO2 column x population count per NO2 grid cell"),
    }

    boundary_geojson = metadata_value(metadatas, "boundaryGeojson", None)
    if isinstance(boundary_geojson, str) and boundary_geojson:
        metadata["boundaryGeojson"] = boundary_geojson

    return metadata


def metadata_value(metadatas: Iterable[Mapping[str, Any]], key: str, default: Any) -> Any:
    for metadata in metadatas:
        value = metadata.get(key)
        if value is not None:
            return value
    return default


def geometry_bounds(geometry: Mapping[str, Any]) -> tuple[float, float, float, float] | None:
    bounds = [float("inf"), float("inf"), float("-inf"), float("-inf")]
    scan_coordinates(geometry.get("coordinates"), bounds)
    if any(not is_finite_number(value) for value in bounds):
        return None
    west, south, east, north = bounds
    if west >= east or south >= north:
        return None
    return west, south, east, north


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


def normalize_season(value: Any, fallback: str) -> str:
    return value if isinstance(value, str) and value in SEASONS else fallback


def normalize_year(value: Any, fallback: int) -> int:
    return int(value) if isinstance(value, int) else fallback


def is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and value == value and value not in {float("inf"), float("-inf")}


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        body = json.load(handle)
    if not isinstance(body, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return body


def load_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return load_json(path)


def write_json(path: Path, payload: Mapping[str, Any], indent: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        if indent is None:
            json.dump(payload, handle, allow_nan=False, separators=(",", ":"))
        else:
            json.dump(payload, handle, allow_nan=False, indent=indent)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Merge NO2 grid cache roots and rebuild metadata from GeoJSON features.")
    parser.add_argument("--source-root", nargs="+", required=True, type=Path, help="Input map_grid/no2 cache roots to merge.")
    parser.add_argument("--out-root", default=DEFAULT_OUT_ROOT, type=Path, help="Output map_grid/no2 root.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    metadata = merge_grid_map_cache(source_roots=args.source_root, out_root=args.out_root)
    print(f"Merged NO2 grid cache to {args.out_root} with {metadata['featureCounts']} features")


if __name__ == "__main__":
    main()
