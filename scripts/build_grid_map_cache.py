from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.dataset import normalize_scores  # noqa: E402
from scripts.build_raw_dataset import (  # noqa: E402
    NO2_UNITS,
    SEASONS,
    detect_no2_files,
    estimate_pixel_area_km2,
    load_no2_grid,
    season_keys_for_month,
)

DEFAULT_OUT_ROOT = BACKEND_ROOT / "app" / "dataset_cache" / "map_grid" / "no2"
DEFAULT_BOUNDARY_GEOJSON = REPO_ROOT / "exposure-frontend" / "src" / "data" / "westAfricaBoundary.json"
GRID_LAYER_NAME = "no2_population_grid"
GRID_VALUE_FIELD = "log10_pixel_exposure"
GRID_DATA_URL_TEMPLATE = "/api/map/no2/grid/{season}/{year}.json"
POPULATION_SOURCE = "GPW v4 population count 2020"
DISPLAY_QUANTILES = (0.02, 0.98)


def build_grid_map_cache(
    no2_dir: Path,
    population_tif: Path,
    boundary_geojson: Path,
    out_root: Path,
    years: Iterable[int],
    min_population: float,
) -> dict[str, Any]:
    selected_years = sorted(set(years))
    if not selected_years:
        raise ValueError("At least one year is required")

    no2_files = [item for item in detect_no2_files(no2_dir) if no2_file_contributes_to_years(item, set(selected_years))]
    if not no2_files:
        raise FileNotFoundError(f"No HAQ NO2 files were found for years: {', '.join(map(str, selected_years))}")

    first_grid = load_no2_grid(no2_files[0].path)
    no2_lat = first_grid["lat"]
    no2_lon = first_grid["lon"]
    lat_edges = coordinate_edges(no2_lat)
    lon_edges = coordinate_edges(no2_lon)
    boundary = load_boundary(boundary_geojson)

    population_grid = aggregate_population_to_no2_grid(
        population_tif=population_tif,
        boundary=boundary,
        no2_lat=no2_lat,
        no2_lon=no2_lon,
        min_population=min_population,
    )
    no2_by_year_season = average_no2_by_year_season(no2_files, selected_years, no2_lat, no2_lon)

    rows_by_group: dict[tuple[int, str], list[dict[str, Any]]] = {}
    all_rows: list[dict[str, Any]] = []
    for year in selected_years:
        for season in SEASONS:
            no2_mean = no2_by_year_season.get((year, season))
            if no2_mean is None:
                continue
            rows = build_feature_rows(
                year=year,
                season=season,
                no2_mean=no2_mean,
                population_grid=population_grid,
                lat_edges=lat_edges,
                lon_edges=lon_edges,
                no2_lat=no2_lat,
                no2_lon=no2_lon,
            )
            if rows:
                rows_by_group[(year, season)] = rows
                all_rows.extend(rows)

    if not all_rows:
        raise ValueError("No valid gridded NO2 x population cells were generated")

    metadata = build_metadata(all_rows, selected_years, min_population, population_tif, boundary_geojson)
    write_cache(out_root, metadata, rows_by_group)
    return metadata


def load_boundary(path: Path) -> Any:
    from shapely.geometry import shape
    from shapely.ops import unary_union

    if not path.exists():
        raise FileNotFoundError(f"Boundary GeoJSON not found: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("type") == "FeatureCollection":
        geometries = [shape(feature["geometry"]) for feature in payload.get("features", []) if feature.get("geometry")]
    elif payload.get("type") in {"Polygon", "MultiPolygon"}:
        geometries = [shape(payload)]
    else:
        raise ValueError("Boundary GeoJSON must be a FeatureCollection, Polygon, or MultiPolygon")

    if not geometries:
        raise ValueError("Boundary GeoJSON did not contain usable geometries")

    boundary = unary_union(geometries)
    if not boundary.is_valid:
        boundary = boundary.buffer(0)
    if boundary.is_empty:
        raise ValueError("Boundary GeoJSON produced an empty geometry")
    return boundary


def aggregate_population_to_no2_grid(
    population_tif: Path,
    boundary: Any,
    no2_lat: Any,
    no2_lon: Any,
    min_population: float,
) -> Any:
    import numpy as np
    import rasterio
    from pyproj import Transformer
    from rasterio.features import geometry_mask
    from rasterio.transform import xy
    from rasterio.windows import Window, from_bounds
    from shapely.geometry import mapping
    from shapely.ops import transform as transform_geometry

    if not population_tif.exists():
        raise FileNotFoundError(f"Population GeoTIFF not found: {population_tif}")

    population_grid = np.zeros((len(no2_lat), len(no2_lon)), dtype="float64")
    lat_edges = coordinate_edges(no2_lat)
    lon_edges = coordinate_edges(no2_lon)

    with rasterio.open(population_tif) as source:
        if source.crs is not None and source.crs.to_string() != "EPSG:4326":
            raster_transformer = Transformer.from_crs("EPSG:4326", source.crs, always_xy=True)
            lonlat_transformer = Transformer.from_crs(source.crs, "EPSG:4326", always_xy=True)
            raster_boundary = transform_geometry(raster_transformer.transform, boundary)
        else:
            lonlat_transformer = None
            raster_boundary = boundary

        window = clamp_window(from_bounds(*raster_boundary.bounds, transform=source.transform), source.width, source.height, Window)
        if window is None:
            raise ValueError("Boundary does not intersect the population raster")

        data = source.read(1, window=window, masked=True)
        transform = source.window_transform(window)
        inside = geometry_mask([mapping(raster_boundary)], out_shape=data.shape, transform=transform, invert=True)
        values = np.asarray(data, dtype="float64")
        valid = inside & np.isfinite(values) & (values > min_population)
        if np.ma.is_masked(data):
            valid &= ~np.ma.getmaskarray(data)
        if source.nodata is not None:
            valid &= values != source.nodata

        valid_rows, valid_cols = np.nonzero(valid)
        if valid_rows.size == 0:
            raise ValueError("No positive population cells were found inside the boundary")

        xs, ys = xy(transform, valid_rows, valid_cols, offset="center")
        pop_lon = np.asarray(xs, dtype="float64")
        pop_lat = np.asarray(ys, dtype="float64")
        if lonlat_transformer is not None:
            pop_lon, pop_lat = lonlat_transformer.transform(pop_lon, pop_lat)
            pop_lon = np.asarray(pop_lon, dtype="float64")
            pop_lat = np.asarray(pop_lat, dtype="float64")

        pop_values = values[valid]
        lat_index = np.searchsorted(lat_edges, pop_lat, side="right") - 1
        lon_index = np.searchsorted(lon_edges, pop_lon, side="right") - 1
        in_grid = (
            (lat_index >= 0)
            & (lat_index < len(no2_lat))
            & (lon_index >= 0)
            & (lon_index < len(no2_lon))
            & np.isfinite(pop_values)
            & (pop_values > min_population)
        )
        if not np.any(in_grid):
            raise ValueError("Population cells did not overlap the NO2 grid")

        np.add.at(population_grid, (lat_index[in_grid], lon_index[in_grid]), pop_values[in_grid])

    return population_grid


def average_no2_by_year_season(no2_files: Iterable[Any], years: list[int], no2_lat: Any, no2_lon: Any) -> dict[tuple[int, str], Any]:
    import numpy as np

    sums: dict[tuple[int, str], Any] = {}
    counts: dict[tuple[int, str], Any] = {}
    year_set = set(years)

    for item in no2_files:
        grid = load_no2_grid(item.path)
        if grid["no2"].shape != (len(no2_lat), len(no2_lon)):
            raise ValueError(f"{item.path.name} grid shape changed unexpectedly")

        values = np.asarray(grid["no2"], dtype="float64")
        valid = np.isfinite(values) & (values > 0)
        for season_year, season in season_keys_for_month(item.year, item.month):
            if season_year not in year_set:
                continue
            key = (season_year, season)
            if key not in sums:
                sums[key] = np.zeros(values.shape, dtype="float64")
                counts[key] = np.zeros(values.shape, dtype="uint16")
            sums[key][valid] += values[valid]
            counts[key][valid] += 1

    output: dict[tuple[int, str], Any] = {}
    for key, value_sum in sums.items():
        count = counts[key]
        averaged = np.full(value_sum.shape, np.nan, dtype="float64")
        np.divide(value_sum, count, out=averaged, where=count > 0)
        output[key] = averaged
    return output


def no2_file_contributes_to_years(item: Any, years: set[int]) -> bool:
    return any(season_year in years for season_year, _season in season_keys_for_month(item.year, item.month))


def build_feature_rows(
    year: int,
    season: str,
    no2_mean: Any,
    population_grid: Any,
    lat_edges: Any,
    lon_edges: Any,
    no2_lat: Any,
    no2_lon: Any,
) -> list[dict[str, Any]]:
    import numpy as np

    pixel_exposure = no2_mean * population_grid
    valid = np.isfinite(no2_mean) & np.isfinite(population_grid) & (population_grid > 0) & (pixel_exposure > 0)
    row_indexes, col_indexes = np.nonzero(valid)
    if row_indexes.size == 0:
        return []

    log_values = np.log10(pixel_exposure[valid])
    scores = normalize_scores({str(index): float(value) for index, value in enumerate(log_values)})
    rows: list[dict[str, Any]] = []

    for output_index, (row_index, col_index) in enumerate(zip(row_indexes, col_indexes, strict=False)):
        west = float(lon_edges[col_index])
        east = float(lon_edges[col_index + 1])
        south = float(lat_edges[row_index])
        north = float(lat_edges[row_index + 1])
        lat = float(no2_lat[row_index])
        population_count = float(population_grid[row_index, col_index])
        no2_column = float(no2_mean[row_index, col_index])
        exposure = float(pixel_exposure[row_index, col_index])
        area_km2 = float(estimate_pixel_area_km2(west, south, east, north, lat))
        rows.append(
            {
                "west": west,
                "south": south,
                "east": east,
                "north": north,
                "lon": float(no2_lon[col_index]),
                "lat": lat,
                "season": season,
                "year": year,
                "no2_column_molec_cm2": no2_column,
                "population_count": population_count,
                "density_people_per_km2": population_count / area_km2 if area_km2 > 0 else 0.0,
                "pixel_exposure": exposure,
                "log10_pixel_exposure": float(log_values[output_index]),
                "npwei": scores[str(output_index)],
            }
        )

    return rows


def build_metadata(
    rows: list[dict[str, Any]],
    years: list[int],
    min_population: float,
    population_tif: Path,
    boundary_geojson: Path,
) -> dict[str, Any]:
    feature_counts: dict[str, int] = defaultdict(int)
    for row in rows:
        feature_counts[f"{row['season']}:{row['year']}"] += 1

    return {
        "availableYears": sorted({int(row["year"]) for row in rows}),
        "requestedYears": years,
        "availableSeasons": [season for season in SEASONS if any(row["season"] == season for row in rows)],
        "dataUrlTemplate": GRID_DATA_URL_TEMPLATE,
        "bounds": [
            min(float(row["west"]) for row in rows),
            min(float(row["south"]) for row in rows),
            max(float(row["east"]) for row in rows),
            max(float(row["north"]) for row in rows),
        ],
        "layerName": GRID_LAYER_NAME,
        "valueField": GRID_VALUE_FIELD,
        "no2Column": numeric_range(rows, "no2_column_molec_cm2"),
        "populationCount": numeric_range(rows, "population_count"),
        "pixelExposure": numeric_range(rows, "pixel_exposure"),
        "log10PixelExposure": numeric_range(rows, "log10_pixel_exposure"),
        "rangesBySeasonYear": numeric_ranges_by_season_year(rows),
        "displayLog10PixelExposure": quantile_range(rows, "log10_pixel_exposure", *DISPLAY_QUANTILES),
        "displayRangesBySeasonYear": display_ranges_by_season_year(rows),
        "displayQuantiles": {
            "field": "log10_pixel_exposure",
            "lower": DISPLAY_QUANTILES[0],
            "upper": DISPLAY_QUANTILES[1],
        },
        "units": {
            "no2Column": NO2_UNITS,
            "populationCount": "people",
            "pixelExposure": "molec cm-2 people",
            "log10PixelExposure": "log10(molec cm-2 people)",
            "npwei": "normalized 0-100 index",
        },
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "seasonYearDefinition": "Annual and JJA use calendar years; DJF is keyed to Jan/Feb year and includes Dec(previous year), Jan, and Feb.",
        "populationSource": POPULATION_SOURCE,
        "populationRaster": population_tif.name,
        "boundaryGeojson": str(boundary_geojson),
        "minimumPopulationPerSourceCell": min_population,
        "visualPixelExposureMin": 0.0,
        "visualPixelExposureThreshold": {
            "field": "pixel_exposure",
            "minExclusive": 0.0,
        },
        "featureCounts": dict(sorted(feature_counts.items())),
        "formula": "PWE = NO2 column x population count per NO2 grid cell",
    }


def write_cache(out_root: Path, metadata: Mapping[str, Any], rows_by_group: Mapping[tuple[int, str], list[dict[str, Any]]]) -> None:
    temp_root = out_root.with_name(f"{out_root.name}.tmp")
    if temp_root.exists():
        shutil.rmtree(temp_root)
    temp_root.mkdir(parents=True, exist_ok=True)

    write_json(temp_root / "metadata.json", metadata, indent=2)
    for (year, season), rows in rows_by_group.items():
        features = [row_to_feature(row) for row in rows]
        feature_collection = {
            "type": "FeatureCollection",
            "features": features,
        }
        write_json(temp_root / season / f"{year}.json", feature_collection)

    if out_root.exists():
        shutil.rmtree(out_root)
    temp_root.rename(out_root)


def row_to_feature(row: Mapping[str, Any]) -> dict[str, Any]:
    west = float(row["west"])
    south = float(row["south"])
    east = float(row["east"])
    north = float(row["north"])
    properties = {
        key: value
        for key, value in row.items()
        if key not in {"west", "south", "east", "north"}
    }
    return {
        "type": "Feature",
        "properties": properties,
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [west, south],
                    [east, south],
                    [east, north],
                    [west, north],
                    [west, south],
                ]
            ],
        },
    }


def coordinate_edges(coordinates: Any) -> Any:
    import numpy as np

    values = np.asarray(coordinates, dtype="float64")
    if values.ndim != 1 or values.size < 2:
        raise ValueError("Grid coordinates must be one-dimensional with at least two values")
    mids = (values[:-1] + values[1:]) / 2
    first = values[0] - (mids[0] - values[0])
    last = values[-1] + (values[-1] - mids[-1])
    return np.concatenate([[first], mids, [last]])


def clamp_window(window: Any, width: int, height: int, window_type: Any) -> Any | None:
    col_start = max(0, math.floor(window.col_off))
    row_start = max(0, math.floor(window.row_off))
    col_stop = min(width, math.ceil(window.col_off + window.width))
    row_stop = min(height, math.ceil(window.row_off + window.height))
    if col_stop <= col_start or row_stop <= row_start:
        return None
    return window_type(col_start, row_start, col_stop - col_start, row_stop - row_start)


def numeric_range(rows: Iterable[Mapping[str, Any]], field: str) -> dict[str, float]:
    values = [float(row[field]) for row in rows if is_finite_number(row.get(field))]
    if not values:
        raise ValueError(f"No finite values are available for {field}")
    return {"min": min(values), "max": max(values)}


def numeric_ranges_by_season_year(rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, dict[str, dict[str, float]]]]:
    output: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    rows_by_group: dict[tuple[str, int], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        season = row.get("season")
        year = row.get("year")
        if not isinstance(season, str) or not isinstance(year, int):
            continue
        rows_by_group[(season, year)].append(row)

    for season in SEASONS:
        for (group_season, year), group_rows in sorted(rows_by_group.items()):
            if group_season != season:
                continue
            output.setdefault(season, {})[str(year)] = {
                "no2Column": numeric_range(group_rows, "no2_column_molec_cm2"),
                "populationCount": numeric_range(group_rows, "population_count"),
                "pixelExposure": numeric_range(group_rows, "pixel_exposure"),
                "log10PixelExposure": numeric_range(group_rows, "log10_pixel_exposure"),
            }
    return output


def display_ranges_by_season_year(rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, dict[str, dict[str, float]]]]:
    output: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    rows_by_group: dict[tuple[str, int], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        season = row.get("season")
        year = row.get("year")
        if not isinstance(season, str) or not isinstance(year, int):
            continue
        rows_by_group[(season, year)].append(row)

    for season in SEASONS:
        for (group_season, year), group_rows in sorted(rows_by_group.items()):
            if group_season != season:
                continue
            output.setdefault(season, {})[str(year)] = {
                "log10PixelExposure": quantile_range(group_rows, "log10_pixel_exposure", *DISPLAY_QUANTILES)
            }
    return output


def quantile_range(rows: Iterable[Mapping[str, Any]], field: str, lower_quantile: float, upper_quantile: float) -> dict[str, float]:
    values = sorted(float(row[field]) for row in rows if is_finite_number(row.get(field)))
    if not values:
        raise ValueError(f"No finite values are available for {field}")
    lower = quantile(values, lower_quantile)
    upper = quantile(values, upper_quantile)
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


def is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def write_json(path: Path, payload: Mapping[str, Any], indent: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        if indent is None:
            json.dump(payload, handle, allow_nan=False, separators=(",", ":"))
        else:
            json.dump(payload, handle, allow_nan=False, indent=indent)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build gridded NO2 x population map cache from HAQ NO2 and GPW files.")
    parser.add_argument("--no2-dir", required=True, type=Path, help="Folder containing HAQ monthly .nc4 files.")
    parser.add_argument("--population-tif", required=True, type=Path, help="Path to gpw-v4-population-count_2020.tif.")
    parser.add_argument("--boundary-geojson", default=DEFAULT_BOUNDARY_GEOJSON, type=Path, help="West Africa boundary GeoJSON.")
    parser.add_argument("--out-root", default=DEFAULT_OUT_ROOT, type=Path, help="Output root for grid cache.")
    parser.add_argument("--years", nargs="+", default=[2024], type=int, help="Calendar years to generate.")
    parser.add_argument(
        "--min-population",
        default=0.0,
        type=float,
        help="Minimum GPW source-cell population to include before aggregation.",
    )
    args = parser.parse_args()

    metadata = build_grid_map_cache(
        no2_dir=args.no2_dir,
        population_tif=args.population_tif,
        boundary_geojson=args.boundary_geojson,
        out_root=args.out_root,
        years=args.years,
        min_population=args.min_population,
    )
    print(
        "Wrote NO2 population grid cache to "
        f"{args.out_root} with {metadata['featureCounts']} features"
    )


if __name__ == "__main__":
    main()
