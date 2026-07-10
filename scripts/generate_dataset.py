from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.dataset import clear_dataset_cache  # noqa: E402
from app.grid_map import clear_no2_grid_cache  # noqa: E402
from app.map_tiles import clear_map_tile_cache  # noqa: E402
from scripts.build_raw_dataset import (  # noqa: E402
    DEFAULT_OUT_DIR,
    DEFAULT_TILE_MAX_ZOOM,
    DEFAULT_TILE_MIN_ZOOM,
    SEASONS,
    build_raw_dataset,
    normalize_years,
)
from scripts.build_grid_map_cache import build_grid_map_cache  # noqa: E402
from scripts.build_map_tiles_from_grid_cache import build_map_tiles_from_grid_cache  # noqa: E402

DATASET_FILENAMES = (
    "country_pwe.json",
    "cities_pwe.json",
    "health_impact.json",
    "summary.json",
    "seasonal_trend.json",
)
DEFAULT_FRONTEND_WEB_DATA_DIR = BACKEND_ROOT.parent / "exposure-frontend" / "src" / "data" / "web_data"


def generate_dataset(
    no2_dir: Path,
    population_tif: Path,
    city_polygons: Path,
    country_polygons: Path,
    backend_cache_dir: Path = DEFAULT_OUT_DIR,
    frontend_web_data_dir: Path | None = DEFAULT_FRONTEND_WEB_DATA_DIR,
    years: Iterable[int] | None = None,
    tile_min_zoom: int = DEFAULT_TILE_MIN_ZOOM,
    tile_max_zoom: int = DEFAULT_TILE_MAX_ZOOM,
    build_map_tiles: bool = True,
    clear_grid_map_cache: bool = True,
    build_grid_derived_map_tiles: bool = True,
) -> dict[str, Any]:
    if tile_min_zoom > tile_max_zoom:
        raise ValueError("tile_min_zoom must be less than or equal to tile_max_zoom")

    selected_years = normalize_years(years)
    uses_grid_derived_tiles = build_map_tiles and build_grid_derived_map_tiles
    with tempfile.TemporaryDirectory(prefix="exposure-dataset-") as temp_dir:
        staging_dir = Path(temp_dir) / "dataset_cache"
        build_raw_dataset(
            no2_dir=no2_dir,
            population_tif=population_tif,
            city_polygons=city_polygons,
            country_polygons=country_polygons,
            out_dir=staging_dir,
            years=selected_years,
            tile_min_zoom=tile_min_zoom,
            tile_max_zoom=tile_max_zoom,
            build_map_tiles=build_map_tiles and not build_grid_derived_map_tiles,
        )
        if uses_grid_derived_tiles:
            grid_root = staging_dir / "map_grid" / "no2"
            build_grid_map_cache(
                no2_dir=no2_dir,
                population_tif=population_tif,
                boundary_geojson=country_polygons,
                out_root=grid_root,
                years=selected_years,
                min_population=0.0,
            )
            build_map_tiles_from_grid_cache(
                grid_root=grid_root,
                out_root=staging_dir / "map_tiles" / "no2",
                tile_min_zoom=tile_min_zoom,
                tile_max_zoom=tile_max_zoom,
            )
        validation = validate_dataset_cache(staging_dir, require_map_tiles=build_map_tiles)
        publish_dataset_cache(
            source_dir=staging_dir,
            backend_cache_dir=backend_cache_dir,
            frontend_web_data_dir=frontend_web_data_dir,
            publish_map_tiles=build_map_tiles,
            clear_grid_map_cache=clear_grid_map_cache and not uses_grid_derived_tiles,
            publish_grid_map_cache=uses_grid_derived_tiles,
        )

    clear_dataset_cache()
    clear_map_tile_cache()
    clear_no2_grid_cache()

    return {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "backend_cache_dir": str(backend_cache_dir),
        "frontend_web_data_dir": str(frontend_web_data_dir) if frontend_web_data_dir is not None else None,
        "requested_years": selected_years,
        "map_tiles": build_map_tiles,
        "map_tiles_source": "map_grid_cache" if uses_grid_derived_tiles else "raw_city_pixels",
        "validation": validation,
    }


def validate_dataset_cache(dataset_dir: Path, require_map_tiles: bool = True) -> dict[str, Any]:
    payloads = {filename: load_json(dataset_dir / filename) for filename in DATASET_FILENAMES}

    country_pwe = require_mapping(payloads["country_pwe.json"], "country_pwe.json")
    cities_pwe = require_mapping(payloads["cities_pwe.json"], "cities_pwe.json")
    health_impact = require_mapping(payloads["health_impact.json"], "health_impact.json")
    summary = require_mapping(payloads["summary.json"], "summary.json")
    seasonal_trend = require_mapping(payloads["seasonal_trend.json"], "seasonal_trend.json")

    if not country_pwe:
        raise ValueError("country_pwe.json must contain at least one country row")
    if not cities_pwe:
        raise ValueError("cities_pwe.json must contain at least one city row")
    if not seasonal_trend:
        raise ValueError("seasonal_trend.json must contain at least one year")

    for country, row in country_pwe.items():
        row_mapping = require_mapping(row, f"country_pwe.json[{country!r}]")
        for season in SEASONS:
            require_number(row_mapping.get(season), f"country_pwe.json[{country!r}].{season}")
        require_number(row_mapping.get("urban_population_millions"), f"country_pwe.json[{country!r}].urban_population_millions")

    for city, row in cities_pwe.items():
        row_mapping = require_mapping(row, f"cities_pwe.json[{city!r}]")
        for season in SEASONS:
            require_number(row_mapping.get(f"{season}_pwe"), f"cities_pwe.json[{city!r}].{season}_pwe")
        require_number(row_mapping.get("urban_pop"), f"cities_pwe.json[{city!r}].urban_pop")

    for season in SEASONS:
        require_mapping(health_impact.get(season), f"health_impact.json.{season}")

    summary_required = (
        "years_covered",
        "months_by_year",
        "partial_years",
        "formula",
        "npwei_formula",
        "normalization_scope",
        "no2_units",
        "generated_at",
        "source_metadata",
    )
    for key in summary_required:
        if key not in summary:
            raise ValueError(f"summary.json is missing required key {key}")

    for year, row in seasonal_trend.items():
        row_mapping = require_mapping(row, f"seasonal_trend.json[{year!r}]")
        for season in SEASONS:
            value = row_mapping.get(season)
            if value is not None:
                require_number(value, f"seasonal_trend.json[{year!r}].{season}")

    tile_count = 0
    if require_map_tiles:
        metadata = require_mapping(load_json(dataset_dir / "map_tiles" / "no2" / "metadata.json"), "map_tiles/no2/metadata.json")
        for key in ("availableYears", "availableSeasons", "tileUrlTemplate", "layerName", "valueField", "generatedAt"):
            if key not in metadata:
                raise ValueError(f"map tile metadata is missing required key {key}")
        tile_count = sum(1 for _ in (dataset_dir / "map_tiles" / "no2").rglob("*.mvt"))
        if tile_count <= 0:
            raise ValueError("map_tiles/no2 must contain at least one .mvt tile")

    return {
        "countries": len(country_pwe),
        "cities": len(cities_pwe),
        "years": sorted(int(year) for year in seasonal_trend),
        "map_tile_count": tile_count,
    }


def publish_dataset_cache(
    source_dir: Path,
    backend_cache_dir: Path,
    frontend_web_data_dir: Path | None = DEFAULT_FRONTEND_WEB_DATA_DIR,
    publish_map_tiles: bool = True,
    clear_grid_map_cache: bool = True,
    publish_grid_map_cache: bool = False,
) -> None:
    backend_cache_dir.mkdir(parents=True, exist_ok=True)

    for filename in DATASET_FILENAMES:
        atomic_copy_file(source_dir / filename, backend_cache_dir / filename)

    if publish_map_tiles:
        publish_tree(source_dir / "map_tiles" / "no2", backend_cache_dir / "map_tiles" / "no2")
    if publish_grid_map_cache:
        publish_tree(source_dir / "map_grid" / "no2", backend_cache_dir / "map_grid" / "no2")
    clear_stale_map_cache_files(backend_cache_dir, clear_grid_map_cache=clear_grid_map_cache)

    if frontend_web_data_dir is not None:
        frontend_web_data_dir.mkdir(parents=True, exist_ok=True)
        for filename in DATASET_FILENAMES:
            atomic_copy_file(source_dir / filename, frontend_web_data_dir / filename)


def clear_stale_map_cache_files(cache_dir: Path, clear_grid_map_cache: bool) -> None:
    for path in (
        cache_dir / "map_tiles" / "no2.tmp",
        cache_dir / "map_tiles" / ".no2.publish-tmp",
        cache_dir / "map_tiles" / ".no2.old",
    ):
        remove_path(path, ignore_errors=True)

    map_tiles_dir = cache_dir / "map_tiles"
    if map_tiles_dir.exists():
        for pattern in (".no2.publish-tmp-*", ".no2.old-*"):
            for path in map_tiles_dir.glob(pattern):
                remove_path(path, ignore_errors=True)

    if clear_grid_map_cache:
        remove_path(cache_dir / "map_grid" / "no2", ignore_errors=True)


def atomic_copy_file(source: Path, target: Path) -> None:
    if not source.exists():
        raise FileNotFoundError(f"Source cache file not found: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_target = target.with_name(f".{target.name}.tmp")
    shutil.copyfile(source, temp_target)
    temp_target.replace(target)


def publish_tree(source: Path, target: Path) -> None:
    if not source.exists():
        raise FileNotFoundError(f"Source cache directory not found: {source}")

    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    temp_target = available_sibling_path(parent / f".{target.name}.publish-tmp")
    old_target = available_sibling_path(parent / f".{target.name}.old")
    shutil.copytree(source, temp_target)

    if target.exists():
        target.rename(old_target)
    temp_target.rename(target)
    remove_path(old_target, ignore_errors=True)


def available_sibling_path(path: Path) -> Path:
    if not path.exists():
        return path

    for index in range(1, 1000):
        candidate = path.with_name(f"{path.name}-{index}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"No available sibling path found for {path}")


def remove_path(path: Path, ignore_errors: bool = False) -> None:
    if not path.exists():
        return
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    except OSError:
        if ignore_errors:
            return
        raise


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required dataset file is missing: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def require_number(value: Any, label: str) -> float:
    if not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    if value != value or value in {float("inf"), float("-inf")}:
        raise ValueError(f"{label} must be finite")
    return float(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate, validate, and publish the exposure dataset cache from raw inputs.")
    parser.add_argument("--no2-dir", required=True, type=Path, help="Folder containing HAQ monthly .nc4 files.")
    parser.add_argument("--population-tif", required=True, type=Path, help="Path to gpw-v4-population-count_2020.tif.")
    parser.add_argument("--city-polygons", required=True, type=Path, help="GeoJSON FeatureCollection with city polygons.")
    parser.add_argument("--country-polygons", required=True, type=Path, help="GeoJSON FeatureCollection with country polygons.")
    parser.add_argument("--backend-cache-dir", default=DEFAULT_OUT_DIR, type=Path, help="Backend dataset_cache directory.")
    parser.add_argument("--frontend-web-data-dir", default=DEFAULT_FRONTEND_WEB_DATA_DIR, type=Path, help="Frontend src/data/web_data directory.")
    parser.add_argument("--skip-frontend-sync", action="store_true", help="Do not copy generated JSON fallback files to the frontend.")
    parser.add_argument("--years", nargs="+", type=int, help="Output years to generate, e.g. --years 2020 2021 2022 2023 2024 2025.")
    parser.add_argument("--tile-min-zoom", default=DEFAULT_TILE_MIN_ZOOM, type=int, help="Minimum vector tile zoom to precompute.")
    parser.add_argument("--tile-max-zoom", default=DEFAULT_TILE_MAX_ZOOM, type=int, help="Maximum vector tile zoom to precompute.")
    parser.add_argument("--skip-map-tiles", action="store_true", help="Only rebuild JSON summary files; do not write MVT map tiles.")
    parser.add_argument(
        "--legacy-raw-map-tiles",
        action="store_true",
        help="Build MVT tiles from raw city/country pixel accumulators instead of the full map_grid/no2 cache.",
    )
    parser.add_argument("--keep-grid-map-cache", action="store_true", help="Keep the legacy grid JSON cache instead of clearing it after tile publish.")
    parser.add_argument("--report-file", type=Path, help="Optional path to write the generation report JSON.")
    args = parser.parse_args()

    report = generate_dataset(
        no2_dir=args.no2_dir,
        population_tif=args.population_tif,
        city_polygons=args.city_polygons,
        country_polygons=args.country_polygons,
        backend_cache_dir=args.backend_cache_dir,
        frontend_web_data_dir=None if args.skip_frontend_sync else args.frontend_web_data_dir,
        years=args.years,
        tile_min_zoom=args.tile_min_zoom,
        tile_max_zoom=args.tile_max_zoom,
        build_map_tiles=not args.skip_map_tiles,
        clear_grid_map_cache=args.legacy_raw_map_tiles and not args.keep_grid_map_cache,
        build_grid_derived_map_tiles=not args.legacy_raw_map_tiles,
    )
    report_json = json.dumps(report, indent=2, sort_keys=True)
    if args.report_file:
        args.report_file.parent.mkdir(parents=True, exist_ok=True)
        args.report_file.write_text(report_json, encoding="utf-8")
    print(report_json)


if __name__ == "__main__":
    main()
