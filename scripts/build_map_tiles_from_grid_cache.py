from __future__ import annotations

import argparse
import json
import math
import shutil
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GRID_ROOT = BACKEND_ROOT / "app" / "dataset_cache" / "map_grid" / "no2"
DEFAULT_OUT_ROOT = BACKEND_ROOT / "app" / "dataset_cache" / "map_tiles" / "no2"
DEFAULT_TILE_MIN_ZOOM = 4
DEFAULT_TILE_MAX_ZOOM = 8
DEFAULT_DENSITY_THRESHOLD = 0.0
DISPLAY_QUANTILES = (0.02, 0.98)
SEASONS = ("Annual", "DJF", "JJA")
MAP_TILE_LAYER_NAME = "no2_pixels"
MAP_TILE_VALUE_FIELD = "log10_pixel_exposure"
MAP_TILE_URL_TEMPLATE = "/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt"

NUMERIC_PROPERTY_FIELDS = (
    "lon",
    "lat",
    "no2_column_molec_cm2",
    "population_count",
    "density_people_per_km2",
    "pixel_exposure",
    "log10_pixel_exposure",
    "npwei",
)
STRING_PROPERTY_FIELDS = ("city", "country")
RANGE_FIELDS = {
    "no2Column": "no2_column_molec_cm2",
    "populationCount": "population_count",
    "pixelExposure": "pixel_exposure",
    "log10PixelExposure": "log10_pixel_exposure",
}


def build_map_tiles_from_grid_cache(
    grid_root: Path = DEFAULT_GRID_ROOT,
    out_root: Path = DEFAULT_OUT_ROOT,
    tile_min_zoom: int = DEFAULT_TILE_MIN_ZOOM,
    tile_max_zoom: int = DEFAULT_TILE_MAX_ZOOM,
    density_threshold: float = DEFAULT_DENSITY_THRESHOLD,
    seasons: Iterable[str] | None = None,
    years: Iterable[int] | None = None,
    append: bool = False,
) -> dict[str, Any]:
    if tile_min_zoom > tile_max_zoom:
        raise ValueError("tile_min_zoom must be less than or equal to tile_max_zoom")
    if density_threshold < 0:
        raise ValueError("density_threshold must be non-negative")

    selected_seasons = tuple(seasons) if seasons is not None else SEASONS
    selected_years = {int(year) for year in years} if years is not None else None
    grid_files = list(iter_grid_files(grid_root, selected_seasons, selected_years))
    if not grid_files:
        raise FileNotFoundError(f"No grid cache JSON files found in {grid_root}")

    out_root = out_root.resolve()
    temp_root = out_root.with_name(f"{out_root.name}.tmp")
    if temp_root.exists():
        shutil.rmtree(temp_root)

    accumulator = MetadataAccumulator()
    existing_groups: set[str] = set()
    if append and out_root.exists():
        shutil.copytree(out_root, temp_root)
        metadata_path = out_root / "metadata.json"
        if metadata_path.exists():
            existing_metadata = load_json(metadata_path)
            accumulator.add_metadata(existing_metadata)
            existing_groups = set(existing_metadata.get("featureCounts", {}))
    else:
        temp_root.mkdir(parents=True, exist_ok=True)

    for season, year, grid_path in grid_files:
        group_key = f"{season}:{year}"
        if append and group_key in existing_groups:
            raise ValueError(f"{group_key} already exists in {out_root}; rerun without --append to rebuild the cache")
        write_tiles_for_grid_file(
            grid_path=grid_path,
            temp_root=temp_root,
            season=season,
            year=year,
            tile_min_zoom=tile_min_zoom,
            tile_max_zoom=tile_max_zoom,
            density_threshold=density_threshold,
            accumulator=accumulator,
        )

    if accumulator.total_features == 0:
        raise ValueError("No grid features met the positive exposure criteria for vector tile generation")

    metadata = accumulator.to_metadata(
        tile_min_zoom=tile_min_zoom,
        tile_max_zoom=tile_max_zoom,
        density_threshold=density_threshold,
        source_grid_root=grid_root,
        source_grid_metadata=load_optional_json(grid_root / "metadata.json"),
    )
    write_json(temp_root / "metadata.json", metadata)

    if out_root.exists():
        shutil.rmtree(out_root)
    temp_root.rename(out_root)
    return metadata


def iter_grid_files(grid_root: Path, seasons: Iterable[str], years: set[int] | None) -> Iterable[tuple[str, int, Path]]:
    for season in seasons:
        season_dir = grid_root / season
        if not season_dir.exists():
            continue
        for path in sorted(season_dir.glob("*.json")):
            try:
                year = int(path.stem)
            except ValueError:
                continue
            if years is not None and year not in years:
                continue
            yield season, year, path


def write_tiles_for_grid_file(
    *,
    grid_path: Path,
    temp_root: Path,
    season: str,
    year: int,
    tile_min_zoom: int,
    tile_max_zoom: int,
    density_threshold: float,
    accumulator: "MetadataAccumulator",
) -> None:
    from mapbox_vector_tile import encode
    import mercantile

    body = load_json(grid_path)
    if body.get("type") != "FeatureCollection" or not isinstance(body.get("features"), list):
        raise ValueError(f"{grid_path} must be a GeoJSON FeatureCollection")

    grouped_features: dict[tuple[int, int, int], list[dict[str, Any]]] = defaultdict(list)
    for feature in body["features"]:
        row = feature_to_tile_row(feature, season, year, density_threshold)
        if row is None:
            continue

        accumulator.add(row)
        west, south, east, north = row["bounds"]
        for zoom in range(tile_min_zoom, tile_max_zoom + 1):
            for tile in mercantile.tiles(west, south, east, north, [zoom]):
                grouped_features[(zoom, tile.x, tile.y)].append(row)

    for (zoom, x, y), rows in grouped_features.items():
        bounds = mercantile.bounds(x, y, zoom)
        tile_bounds = (bounds.west, bounds.south, bounds.east, bounds.north)
        features = []
        for row in rows:
            geometry = clipped_box_geometry(row["bounds"], tile_bounds)
            if geometry is None:
                continue
            features.append({"geometry": geometry, "properties": row["properties"]})

        if not features:
            continue

        tile_bytes = encode(
            [{"name": MAP_TILE_LAYER_NAME, "features": features}],
            default_options={
                "quantize_bounds": (bounds.west, bounds.south, bounds.east, bounds.north),
                "extents": 4096,
            },
        )
        tile_path = temp_root / season / str(year) / str(zoom) / str(x) / f"{y}.mvt"
        tile_path.parent.mkdir(parents=True, exist_ok=True)
        tile_path.write_bytes(tile_bytes)


def feature_to_tile_row(
    feature: Mapping[str, Any],
    season: str,
    year: int,
    density_threshold: float,
) -> dict[str, Any] | None:
    properties = feature.get("properties")
    geometry_body = feature.get("geometry")
    if not isinstance(properties, Mapping) or not isinstance(geometry_body, Mapping):
        return None

    density = as_finite_float(properties.get("density_people_per_km2"))
    population = as_finite_float(properties.get("population_count"))
    pixel_exposure = as_finite_float(properties.get("pixel_exposure"))
    log_exposure = as_finite_float(properties.get("log10_pixel_exposure"))
    if (
        density is None
        or population is None
        or pixel_exposure is None
        or log_exposure is None
        or density < density_threshold
        or population <= 0
        or pixel_exposure <= 0
    ):
        return None

    bounds = geometry_bounds(geometry_body)
    if bounds is None:
        return None

    tile_properties = normalize_feature_properties(properties, season, year)
    return {
        "bounds": bounds,
        "properties": tile_properties,
    }


def geometry_bounds(geometry: Mapping[str, Any]) -> tuple[float, float, float, float] | None:
    positions = list(iter_positions(geometry.get("coordinates")))
    if not positions:
        return None

    longitudes = [position[0] for position in positions]
    latitudes = [position[1] for position in positions]
    west = min(longitudes)
    south = min(latitudes)
    east = max(longitudes)
    north = max(latitudes)
    if west >= east or south >= north:
        return None
    return float(west), float(south), float(east), float(north)


def iter_positions(coordinates: Any) -> Iterable[tuple[float, float]]:
    if (
        isinstance(coordinates, list)
        and len(coordinates) >= 2
        and isinstance(coordinates[0], (int, float))
        and isinstance(coordinates[1], (int, float))
        and math.isfinite(float(coordinates[0]))
        and math.isfinite(float(coordinates[1]))
    ):
        yield float(coordinates[0]), float(coordinates[1])
        return

    if isinstance(coordinates, list):
        for item in coordinates:
            yield from iter_positions(item)


def clipped_box_geometry(
    feature_bounds: tuple[float, float, float, float],
    tile_bounds: tuple[float, float, float, float],
) -> dict[str, Any] | None:
    west = max(feature_bounds[0], tile_bounds[0])
    south = max(feature_bounds[1], tile_bounds[1])
    east = min(feature_bounds[2], tile_bounds[2])
    north = min(feature_bounds[3], tile_bounds[3])
    if west >= east or south >= north:
        return None

    return {
        "type": "Polygon",
        "coordinates": [[
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]],
    }


def normalize_feature_properties(properties: Mapping[str, Any], season: str, year: int) -> dict[str, Any]:
    normalized: dict[str, Any] = {"season": season, "year": int(year)}
    for field in NUMERIC_PROPERTY_FIELDS:
        value = as_finite_float(properties.get(field))
        if value is not None:
            normalized[field] = value

    for field in STRING_PROPERTY_FIELDS:
        value = properties.get(field)
        if isinstance(value, str) and value:
            normalized[field] = value

    return normalized


class MetadataAccumulator:
    def __init__(self) -> None:
        self.available_years: set[int] = set()
        self.available_seasons: set[str] = set()
        self.feature_counts: dict[str, int] = defaultdict(int)
        self.bounds: list[float | None] = [None, None, None, None]
        self.ranges: dict[str, list[float | None]] = {key: [None, None] for key in RANGE_FIELDS}
        self.ranges_by_group: dict[str, dict[str, list[float | None]]] = defaultdict(empty_range_fields)
        self.display_values: list[float] = []
        self.display_values_by_group: dict[str, list[float]] = defaultdict(list)
        self.display_ranges_by_group: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
        self.display_range: dict[str, float] | None = None
        self.total_features = 0

    def add(self, row: Mapping[str, Any]) -> None:
        properties = row["properties"]
        season = str(properties["season"])
        year = int(properties["year"])
        group_key = f"{season}:{year}"
        west, south, east, north = row["bounds"]

        self.available_years.add(year)
        self.available_seasons.add(season)
        self.feature_counts[group_key] += 1
        self.total_features += 1
        self.bounds = [
            min_defined(self.bounds[0], west),
            min_defined(self.bounds[1], south),
            max_defined(self.bounds[2], east),
            max_defined(self.bounds[3], north),
        ]

        for metadata_key, property_key in RANGE_FIELDS.items():
            value = as_finite_float(properties.get(property_key))
            if value is None:
                continue
            self.ranges[metadata_key] = [
                min_defined(self.ranges[metadata_key][0], value),
                max_defined(self.ranges[metadata_key][1], value),
            ]
            self.ranges_by_group[group_key][metadata_key] = [
                min_defined(self.ranges_by_group[group_key][metadata_key][0], value),
                max_defined(self.ranges_by_group[group_key][metadata_key][1], value),
            ]

        log_exposure = as_finite_float(properties.get("log10_pixel_exposure"))
        if log_exposure is not None:
            self.display_values.append(log_exposure)
            self.display_values_by_group[group_key].append(log_exposure)

    def add_metadata(self, metadata: Mapping[str, Any]) -> None:
        self.available_years.update(int(year) for year in metadata.get("availableYears", []) if isinstance(year, int))
        self.available_seasons.update(str(season) for season in metadata.get("availableSeasons", []) if isinstance(season, str))

        feature_counts = metadata.get("featureCounts", {})
        if isinstance(feature_counts, Mapping):
            for key, value in feature_counts.items():
                if isinstance(key, str) and isinstance(value, int):
                    self.feature_counts[key] += value
                    self.total_features += value

        bounds = metadata.get("bounds")
        if isinstance(bounds, list) and len(bounds) == 4 and all(as_finite_float(value) is not None for value in bounds):
            self.bounds = [
                min_defined(self.bounds[0], float(bounds[0])),
                min_defined(self.bounds[1], float(bounds[1])),
                max_defined(self.bounds[2], float(bounds[2])),
                max_defined(self.bounds[3], float(bounds[3])),
            ]

        for metadata_key in RANGE_FIELDS:
            value = metadata.get(metadata_key)
            if not isinstance(value, Mapping):
                continue
            min_value = as_finite_float(value.get("min"))
            max_value = as_finite_float(value.get("max"))
            if min_value is None or max_value is None:
                continue
            self.ranges[metadata_key] = [
                min_defined(self.ranges[metadata_key][0], min_value),
                max_defined(self.ranges[metadata_key][1], max_value),
            ]

        ranges_by_season_year = metadata.get("rangesBySeasonYear")
        if isinstance(ranges_by_season_year, Mapping):
            for season, years in ranges_by_season_year.items():
                if not isinstance(season, str) or not isinstance(years, Mapping):
                    continue
                for year, ranges in years.items():
                    if not isinstance(ranges, Mapping):
                        continue
                    group_key = f"{season}:{year}"
                    for metadata_key in RANGE_FIELDS:
                        value = ranges.get(metadata_key)
                        if not isinstance(value, Mapping):
                            continue
                        min_value = as_finite_float(value.get("min"))
                        max_value = as_finite_float(value.get("max"))
                        if min_value is None or max_value is None:
                            continue
                        self.ranges_by_group[group_key][metadata_key] = [
                            min_defined(self.ranges_by_group[group_key][metadata_key][0], min_value),
                            max_defined(self.ranges_by_group[group_key][metadata_key][1], max_value),
                        ]

        display_log_range = metadata.get("displayLog10PixelExposure")
        if isinstance(display_log_range, Mapping):
            min_value = as_finite_float(display_log_range.get("min"))
            max_value = as_finite_float(display_log_range.get("max"))
            if min_value is not None and max_value is not None:
                self.display_range = {"min": min_value, "max": max_value, "p02": min_value, "p98": max_value}

        display_ranges_by_season_year = metadata.get("displayRangesBySeasonYear")
        if isinstance(display_ranges_by_season_year, Mapping):
            for season, years in display_ranges_by_season_year.items():
                if not isinstance(season, str) or not isinstance(years, Mapping):
                    continue
                for year, ranges in years.items():
                    if not isinstance(year, str) or not isinstance(ranges, Mapping):
                        continue
                    log_range = ranges.get("log10PixelExposure")
                    if not isinstance(log_range, Mapping):
                        continue
                    min_value = as_finite_float(log_range.get("min"))
                    max_value = as_finite_float(log_range.get("max"))
                    if min_value is None or max_value is None:
                        continue
                    self.display_ranges_by_group[f"{season}:{year}"]["log10PixelExposure"] = {
                        "min": min_value,
                        "max": max_value,
                        "p02": min_value,
                        "p98": max_value,
                    }

    def to_metadata(
        self,
        *,
        tile_min_zoom: int,
        tile_max_zoom: int,
        density_threshold: float,
        source_grid_root: Path,
        source_grid_metadata: Mapping[str, Any] | None,
    ) -> dict[str, Any]:
        metadata = {
            "availableYears": sorted(self.available_years),
            "availableSeasons": [season for season in SEASONS if season in self.available_seasons],
            "tileUrlTemplate": MAP_TILE_URL_TEMPLATE,
            "bounds": require_bounds(self.bounds),
            "minzoom": tile_min_zoom,
            "maxzoom": tile_max_zoom,
            "layerName": MAP_TILE_LAYER_NAME,
            "valueField": MAP_TILE_VALUE_FIELD,
            "no2Column": require_range(self.ranges["no2Column"], "no2Column"),
            "populationCount": require_range(self.ranges["populationCount"], "populationCount"),
            "pixelExposure": require_range(self.ranges["pixelExposure"], "pixelExposure"),
            "log10PixelExposure": require_range(self.ranges["log10PixelExposure"], "log10PixelExposure"),
            "rangesBySeasonYear": ranges_by_season_year_to_metadata(self.ranges_by_group),
            "displayLog10PixelExposure": self.combined_display_range(),
            "displayRangesBySeasonYear": display_ranges_by_season_year_to_metadata(
                self.display_values_by_group,
                self.display_ranges_by_group,
            ),
            "displayQuantiles": {
                "field": "log10_pixel_exposure",
                "lower": DISPLAY_QUANTILES[0],
                "upper": DISPLAY_QUANTILES[1],
            },
            "units": {
                "no2Column": "molec cm-2",
                "populationCount": "people",
                "pixelExposure": "molec cm-2 people",
                "log10PixelExposure": "log10(molec cm-2 people)",
                "npwei": "normalized 0-100 index",
            },
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "urbanThresholdPeoplePerKm2": density_threshold,
            "visualDensityThresholdPeoplePerKm2": density_threshold,
            "visualPixelExposureMin": 0.0,
            "visualPixelExposureThreshold": {
                "field": "pixel_exposure",
                "minExclusive": 0.0,
            },
            "source": "map_grid_cache",
            "sourceGridRoot": str(source_grid_root),
            "featureCounts": dict(sorted(self.feature_counts.items())),
            "featureProperties": [
                "lon",
                "lat",
                "season",
                "year",
                "city",
                "country",
                "no2_column_molec_cm2",
                "population_count",
                "density_people_per_km2",
                "pixel_exposure",
                "log10_pixel_exposure",
                "npwei",
            ],
        }
        if source_grid_metadata and isinstance(source_grid_metadata.get("seasonYearDefinition"), str):
            metadata["seasonYearDefinition"] = source_grid_metadata["seasonYearDefinition"]
        return metadata

    def combined_display_range(self) -> dict[str, float]:
        if self.display_values:
            return quantile_range_from_values(self.display_values, *DISPLAY_QUANTILES)
        if self.display_range is not None:
            return self.display_range
        raise ValueError("No finite display values are available for log10PixelExposure")


def empty_range_fields() -> dict[str, list[float | None]]:
    return {key: [None, None] for key in RANGE_FIELDS}


def ranges_by_season_year_to_metadata(
    ranges_by_group: Mapping[str, Mapping[str, list[float | None]]],
) -> dict[str, dict[str, dict[str, dict[str, float]]]]:
    output: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    for group_key, ranges in sorted(ranges_by_group.items()):
        season, _, year = group_key.partition(":")
        if not season or not year:
            continue
        output.setdefault(season, {})[year] = {
            metadata_key: require_range(list(values), metadata_key)
            for metadata_key, values in ranges.items()
            if values[0] is not None and values[1] is not None
        }
    return output


def display_ranges_by_season_year_to_metadata(
    values_by_group: Mapping[str, list[float]],
    existing_ranges_by_group: Mapping[str, Mapping[str, dict[str, float]]],
) -> dict[str, dict[str, dict[str, dict[str, float]]]]:
    output: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    group_keys = sorted(set(values_by_group) | set(existing_ranges_by_group))
    for group_key in group_keys:
        season, _, year = group_key.partition(":")
        if not season or not year:
            continue
        values = values_by_group.get(group_key) or []
        if values:
            display_range = quantile_range_from_values(values, *DISPLAY_QUANTILES)
        else:
            existing_range = existing_ranges_by_group.get(group_key, {}).get("log10PixelExposure")
            if not existing_range:
                continue
            display_range = dict(existing_range)
        output.setdefault(season, {})[year] = {"log10PixelExposure": display_range}
    return output


def quantile_range_from_values(values: Iterable[float], lower_quantile: float, upper_quantile: float) -> dict[str, float]:
    sorted_values = sorted(value for value in values if math.isfinite(float(value)))
    if not sorted_values:
        raise ValueError("No finite values are available for display quantiles")
    lower = quantile(sorted_values, lower_quantile)
    upper = quantile(sorted_values, upper_quantile)
    return {"min": lower, "max": upper, "p02": lower, "p98": upper}


def quantile(sorted_values: list[float], percentile: float) -> float:
    clamped = min(1.0, max(0.0, percentile))
    position = (len(sorted_values) - 1) * clamped
    lower_index = math.floor(position)
    upper_index = math.ceil(position)
    lower_value = sorted_values[lower_index]
    upper_value = sorted_values[upper_index]
    ratio = position - lower_index
    return float(lower_value + (upper_value - lower_value) * ratio)


def as_finite_float(value: Any) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def min_defined(current: float | None, value: float) -> float:
    return value if current is None else min(current, value)


def max_defined(current: float | None, value: float) -> float:
    return value if current is None else max(current, value)


def require_bounds(bounds: list[float | None]) -> list[float]:
    if any(value is None for value in bounds):
        raise ValueError("No finite tile bounds were generated")
    return [float(value) for value in bounds if value is not None]


def require_range(values: list[float | None], name: str) -> dict[str, float]:
    if values[0] is None or values[1] is None:
        raise ValueError(f"No finite values are available for {name}")
    return {"min": float(values[0]), "max": float(values[1])}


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


def write_json(path: Path, body: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build NO2 MVT cache from the existing gridded NO2 GeoJSON cache.")
    parser.add_argument("--grid-root", default=DEFAULT_GRID_ROOT, type=Path, help="Input root containing map_grid/no2 season/year JSON files.")
    parser.add_argument("--out-root", default=DEFAULT_OUT_ROOT, type=Path, help="Output root for map_tiles/no2 MVT files.")
    parser.add_argument("--tile-min-zoom", default=DEFAULT_TILE_MIN_ZOOM, type=int, help="Minimum vector tile zoom.")
    parser.add_argument("--tile-max-zoom", default=DEFAULT_TILE_MAX_ZOOM, type=int, help="Maximum vector tile zoom.")
    parser.add_argument("--density-threshold", default=DEFAULT_DENSITY_THRESHOLD, type=float, help="Minimum density_people_per_km2 to include.")
    parser.add_argument("--seasons", nargs="+", choices=SEASONS, help="Optional seasons to tile.")
    parser.add_argument("--years", nargs="+", type=int, help="Optional years to tile.")
    parser.add_argument("--append", action="store_true", help="Append new season/year groups to an existing tile cache.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    metadata = build_map_tiles_from_grid_cache(
        grid_root=args.grid_root,
        out_root=args.out_root,
        tile_min_zoom=args.tile_min_zoom,
        tile_max_zoom=args.tile_max_zoom,
        density_threshold=args.density_threshold,
        seasons=args.seasons,
        years=args.years,
        append=args.append,
    )
    tile_count = sum(1 for _ in args.out_root.rglob("*.mvt"))
    print(
        "Wrote NO2 vector tile cache to "
        f"{args.out_root} with {tile_count} tiles and {metadata['featureCounts']} source features"
    )


if __name__ == "__main__":
    main()
