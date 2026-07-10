from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.dataset import RISK_TIERS, get_risk_tier, normalize_scores  # noqa: E402

NO2_GLOB = "HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_*.nc4"
NO2_FILENAME_RE = re.compile(r"HAQ_TROPOMI_NO2_GLOBAL_QA75_L3_Monthly_(?P<month>\d{2})(?P<year>\d{4})")
NO2_VARIABLE = "Tropospheric_NO2"
LATITUDE_VARIABLE = "Latitude"
LONGITUDE_VARIABLE = "Longitude"
NUMBER_OBS_VARIABLE = "Number_obs"
NO2_UNITS = "molec cm-2"
POPULATION_SOURCE = "GPW v4 population count 2020"
DEFAULT_OUT_DIR = BACKEND_ROOT / "app" / "dataset_cache"
SEASONS = ("Annual", "DJF", "JJA")
URBAN_THRESHOLD_PEOPLE_PER_KM2 = 50.0
MAP_TILE_VISUAL_DENSITY_THRESHOLD_PEOPLE_PER_KM2 = 0.0
MAP_TILE_DISPLAY_QUANTILES = (0.02, 0.98)
DEFAULT_TILE_MIN_ZOOM = 4
DEFAULT_TILE_MAX_ZOOM = 8
MAP_TILE_LAYER_NAME = "no2_pixels"
MAP_TILE_VALUE_FIELD = "log10_pixel_exposure"
MAP_TILE_URL_TEMPLATE = "/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt"
CITY_NAME_FIELDS = ("city", "City", "CITY", "name", "Name", "NAME", "city_name", "CITY_NAME", "urban_area", "URBAN_AREA")
COUNTRY_FIELDS = ("country", "Country", "COUNTRY", "adm0_name", "ADM0_NAME", "admin", "ADMIN", "nation", "NATION")
COUNTRY_NAME_FIELDS = COUNTRY_FIELDS + ("name", "Name", "NAME", "sovereignt", "SOVEREIGNT")


@dataclass(frozen=True)
class No2File:
    path: Path
    year: int
    month: int


@dataclass(frozen=True)
class CityPolygon:
    name: str
    country: str
    geometry: Any


@dataclass(frozen=True)
class CityPopulation:
    name: str
    country: str
    centroid_lon: float
    centroid_lat: float
    lon: Any
    lat: Any
    population: Any
    west: Any | None = None
    south: Any | None = None
    east: Any | None = None
    north: Any | None = None
    density_people_per_km2: Any | None = None

    @property
    def population_total(self) -> float:
        return float(self.population.sum())

    def population_total_above_density(self, threshold_people_per_km2: float) -> float:
        if self.density_people_per_km2 is None:
            return self.population_total

        import numpy as np

        population = np.asarray(self.population, dtype="float64")
        density = np.asarray(self.density_people_per_km2, dtype="float64")
        valid = np.isfinite(population) & (population > 0) & np.isfinite(density) & (density >= threshold_people_per_km2)
        if not np.any(valid):
            return 0.0
        return float(np.sum(population[valid]))


@dataclass
class MapPixelAccumulator:
    city: str
    country: str
    lon: float
    lat: float
    west: float
    south: float
    east: float
    north: float
    population_count: float
    density_people_per_km2: float
    no2_sum_by_key: dict[tuple[int, str], float] = field(default_factory=lambda: defaultdict(float))
    count_by_key: dict[tuple[int, str], int] = field(default_factory=lambda: defaultdict(int))

    def add(self, year: int, season: str, no2_column: float) -> None:
        if not math.isfinite(no2_column):
            return
        key = (year, season)
        self.no2_sum_by_key[key] += no2_column
        self.count_by_key[key] += 1


@dataclass
class WeightedAccumulator:
    numerator: float = 0.0
    denominator: float = 0.0

    def add(self, numerator: float, denominator: float) -> None:
        if denominator <= 0 or not math.isfinite(numerator) or not math.isfinite(denominator):
            return
        self.numerator += numerator
        self.denominator += denominator

    def value(self) -> float | None:
        if self.denominator <= 0:
            return None
        return self.numerator / self.denominator


@dataclass
class CityAccumulator:
    city: CityPopulation
    seasons: dict[str, WeightedAccumulator] = field(default_factory=lambda: {season: WeightedAccumulator() for season in SEASONS})
    monthly_coverages: list[float] = field(default_factory=list)
    monthly_number_obs: list[float] = field(default_factory=list)


def parse_no2_monthly_filename(path: str | Path) -> tuple[int, int]:
    match = NO2_FILENAME_RE.search(Path(path).name)
    if not match:
        raise ValueError(f"Could not parse MMYYYY from HAQ monthly filename: {path}")

    month = int(match.group("month"))
    year = int(match.group("year"))
    if not 1 <= month <= 12:
        raise ValueError(f"Invalid HAQ monthly filename month {month:02d}: {path}")

    return year, month


def detect_no2_files(no2_dir: Path) -> list[No2File]:
    if not no2_dir.exists() or not no2_dir.is_dir():
        raise FileNotFoundError(f"NO2 directory not found: {no2_dir}")

    files = []
    for path in sorted(no2_dir.glob(NO2_GLOB)):
        year, month = parse_no2_monthly_filename(path)
        files.append(No2File(path=path, year=year, month=month))

    if not files:
        raise FileNotFoundError(f"No HAQ monthly NetCDF4 files matched {NO2_GLOB} in {no2_dir}")

    return sorted(files, key=lambda item: (item.year, item.month, item.path.name))


def normalize_years(years: Iterable[int] | None) -> list[int] | None:
    if years is None:
        return None

    selected_years = sorted(set(int(year) for year in years))
    if not selected_years:
        raise ValueError("At least one year is required when filtering raw NO2 files")
    return selected_years


def no2_file_contributes_to_years(item: No2File, years: set[int]) -> bool:
    return any(season_year in years for season_year, _season in season_keys_for_month(item.year, item.month))


def filter_no2_files_for_years(files: Iterable[No2File], years: Iterable[int] | None) -> list[No2File]:
    selected_years = normalize_years(years)
    if selected_years is None:
        return list(files)

    year_set = set(selected_years)
    filtered = [item for item in files if no2_file_contributes_to_years(item, year_set)]
    if not filtered:
        raise FileNotFoundError(f"No HAQ NO2 files contributed to requested years: {', '.join(map(str, selected_years))}")
    return filtered


def coverage_metadata(files: Iterable[No2File], years: Iterable[int] | None = None) -> dict[str, Any]:
    selected_years = normalize_years(years)
    year_set = set(selected_years) if selected_years is not None else None
    months_by_year: dict[int, set[int]] = defaultdict(set)
    for item in files:
        if year_set is not None and item.year not in year_set:
            continue
        months_by_year[item.year].add(item.month)

    years = sorted(months_by_year)
    return {
        "years_covered": years,
        "months_by_year": {str(year): sorted(months_by_year[year]) for year in years},
        "partial_years": {
            str(year): {
                "months": sorted(months_by_year[year]),
                "expected_months": 12,
                "observed_months": len(months_by_year[year]),
            }
            for year in years
            if len(months_by_year[year]) < 12
        },
    }


def seasons_for_month(month: int) -> tuple[str, ...]:
    seasons = ["Annual"]
    if month in {12, 1, 2}:
        seasons.append("DJF")
    if month in {6, 7, 8}:
        seasons.append("JJA")
    return tuple(seasons)


def season_year_for_month(year: int, month: int, season: str) -> int:
    if season == "DJF" and month == 12:
        return year + 1
    return year


def season_keys_for_month(year: int, month: int) -> tuple[tuple[int, str], ...]:
    return tuple((season_year_for_month(year, month, season), season) for season in seasons_for_month(month))


def load_city_polygons(path: Path) -> list[CityPolygon]:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"City polygons GeoJSON not found: {path}")
    if path.suffix.lower() not in {".geojson", ".json"}:
        raise ValueError(f"City polygons must be a GeoJSON file: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"City polygons file is not valid GeoJSON: {path}") from exc

    if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
        raise ValueError("City polygons GeoJSON must be a FeatureCollection with features")

    from shapely.geometry import shape

    rows: list[CityPolygon] = []
    missing_properties = []
    bad_geometries = []

    for index, feature in enumerate(payload["features"], start=1):
        properties = feature.get("properties") or {}
        name = first_property(properties, CITY_NAME_FIELDS)
        country = first_property(properties, COUNTRY_FIELDS)
        if not name or not country:
            missing_properties.append(index)
            continue

        try:
            geometry = shape(feature.get("geometry"))
        except Exception:  # noqa: BLE001 - shapely raises multiple geometry exceptions here.
            bad_geometries.append(index)
            continue

        if geometry.is_empty or geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            bad_geometries.append(index)
            continue
        if not geometry.is_valid:
            geometry = geometry.buffer(0)
        if geometry.is_empty or geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            bad_geometries.append(index)
            continue

        rows.append(CityPolygon(name=name, country=country, geometry=geometry))

    if missing_properties:
        raise ValueError(
            "City polygons GeoJSON has feature(s) without usable city name/country properties: "
            f"{', '.join(map(str, missing_properties[:10]))}"
        )
    if bad_geometries:
        raise ValueError(
            "City polygons GeoJSON has feature(s) without valid polygon geometries: "
            f"{', '.join(map(str, bad_geometries[:10]))}"
        )
    if not rows:
        raise ValueError("City polygons GeoJSON did not contain any usable polygon features")

    return rows


def load_country_polygons(path: Path) -> list[CityPolygon]:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Country polygons GeoJSON not found: {path}")
    if path.suffix.lower() not in {".geojson", ".json"}:
        raise ValueError(f"Country polygons must be a GeoJSON file: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Country polygons file is not valid GeoJSON: {path}") from exc

    if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
        raise ValueError("Country polygons GeoJSON must be a FeatureCollection with features")

    from shapely.geometry import shape

    rows: list[CityPolygon] = []
    missing_properties = []
    bad_geometries = []

    for index, feature in enumerate(payload["features"], start=1):
        properties = feature.get("properties") or {}
        name = first_property(properties, COUNTRY_NAME_FIELDS)
        if not name:
            missing_properties.append(index)
            continue

        try:
            geometry = shape(feature.get("geometry"))
        except Exception:  # noqa: BLE001 - shapely raises multiple geometry exceptions here.
            bad_geometries.append(index)
            continue

        if geometry.is_empty or geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            bad_geometries.append(index)
            continue
        if not geometry.is_valid:
            geometry = geometry.buffer(0)
        if geometry.is_empty or geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            bad_geometries.append(index)
            continue

        rows.append(CityPolygon(name=name, country=name, geometry=geometry))

    if missing_properties:
        raise ValueError(
            "Country polygons GeoJSON has feature(s) without usable country name properties: "
            f"{', '.join(map(str, missing_properties[:10]))}"
        )
    if bad_geometries:
        raise ValueError(
            "Country polygons GeoJSON has feature(s) without valid polygon geometries: "
            f"{', '.join(map(str, bad_geometries[:10]))}"
        )
    if not rows:
        raise ValueError("Country polygons GeoJSON did not contain any usable polygon features")

    return rows


def first_property(properties: Mapping[str, Any], names: Iterable[str]) -> str | None:
    for name in names:
        value = properties.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            return str(value)
    return None


def extract_city_population(population_tif: Path, cities: list[CityPolygon]) -> list[CityPopulation]:
    if not population_tif.exists() or not population_tif.is_file():
        raise FileNotFoundError(f"Population GeoTIFF not found: {population_tif}")

    import numpy as np
    import rasterio
    from pyproj import Transformer
    from rasterio.features import geometry_mask
    from rasterio.transform import xy
    from rasterio.windows import Window, from_bounds
    from shapely.geometry import mapping
    from shapely.ops import transform as transform_geometry

    rows: list[CityPopulation] = []

    with rasterio.open(population_tif) as source:
        if source.crs is None:
            raster_transformer = None
            lonlat_transformer = None
        else:
            raster_transformer = Transformer.from_crs("EPSG:4326", source.crs, always_xy=True)
            lonlat_transformer = Transformer.from_crs(source.crs, "EPSG:4326", always_xy=True)

        for city in cities:
            raster_geometry = (
                transform_geometry(raster_transformer.transform, city.geometry) if raster_transformer is not None else city.geometry
            )
            window = clamp_window(from_bounds(*raster_geometry.bounds, transform=source.transform), source.width, source.height, Window)
            if window is None:
                raise ValueError(f"City polygon does not intersect the population raster: {city.name}, {city.country}")

            data = source.read(1, window=window, masked=True)
            transform = source.window_transform(window)
            inside = geometry_mask([mapping(raster_geometry)], out_shape=data.shape, transform=transform, invert=True)
            values = np.asarray(data, dtype="float64")
            valid = inside & np.isfinite(values) & (values > 0)
            if np.ma.is_masked(data):
                valid &= ~np.ma.getmaskarray(data)
            if source.nodata is not None:
                valid &= values != source.nodata

            valid_rows, valid_cols = np.nonzero(valid)
            if valid_rows.size == 0:
                raise ValueError(f"City polygon has no positive GPW population cells: {city.name}, {city.country}")

            xs, ys = xy(transform, valid_rows, valid_cols, offset="center")
            lon = np.asarray(xs, dtype="float64")
            lat = np.asarray(ys, dtype="float64")
            west_raw, north_raw = xy(transform, valid_rows, valid_cols, offset="ul")
            east_raw, south_raw = xy(transform, valid_rows, valid_cols, offset="lr")
            west = np.asarray(west_raw, dtype="float64")
            east = np.asarray(east_raw, dtype="float64")
            south = np.asarray(south_raw, dtype="float64")
            north = np.asarray(north_raw, dtype="float64")
            if lonlat_transformer is not None:
                lon, lat = lonlat_transformer.transform(lon, lat)
                lon = np.asarray(lon, dtype="float64")
                lat = np.asarray(lat, dtype="float64")
                west, north = lonlat_transformer.transform(west, north)
                east, south = lonlat_transformer.transform(east, south)
                west = np.asarray(west, dtype="float64")
                east = np.asarray(east, dtype="float64")
                south = np.asarray(south, dtype="float64")
                north = np.asarray(north, dtype="float64")

            west, east = np.minimum(west, east), np.maximum(west, east)
            south, north = np.minimum(south, north), np.maximum(south, north)
            population = np.asarray(values[valid], dtype="float64")
            pixel_area_km2 = estimate_pixel_area_km2(west, south, east, north, lat)
            density_people_per_km2 = np.divide(
                population,
                pixel_area_km2,
                out=np.zeros(population.shape, dtype="float64"),
                where=pixel_area_km2 > 0,
            )

            centroid = city.geometry.centroid
            rows.append(
                CityPopulation(
                    name=city.name,
                    country=city.country,
                    centroid_lon=float(centroid.x),
                    centroid_lat=float(centroid.y),
                    lon=lon,
                    lat=lat,
                    population=population,
                    west=west,
                    south=south,
                    east=east,
                    north=north,
                    density_people_per_km2=density_people_per_km2,
                )
            )

    return rows


def clamp_window(window: Any, width: int, height: int, window_type: Any) -> Any | None:
    col_start = max(0, math.floor(window.col_off))
    row_start = max(0, math.floor(window.row_off))
    col_stop = min(width, math.ceil(window.col_off + window.width))
    row_stop = min(height, math.ceil(window.row_off + window.height))
    if col_stop <= col_start or row_stop <= row_start:
        return None
    return window_type(col_start, row_start, col_stop - col_start, row_stop - row_start)


def estimate_pixel_area_km2(west: Any, south: Any, east: Any, north: Any, center_lat: Any) -> Any:
    import numpy as np

    lat_height_km = np.abs(np.asarray(north, dtype="float64") - np.asarray(south, dtype="float64")) * 111.32
    lon_width_km = (
        np.abs(np.asarray(east, dtype="float64") - np.asarray(west, dtype="float64"))
        * 111.32
        * np.maximum(0.01, np.cos(np.deg2rad(np.asarray(center_lat, dtype="float64"))))
    )
    return lat_height_km * lon_width_km


def load_no2_grid(path: Path) -> dict[str, Any]:
    import numpy as np
    import xarray as xr

    with xr.open_dataset(path, engine="h5netcdf") as dataset:
        for variable in (NO2_VARIABLE, LATITUDE_VARIABLE, LONGITUDE_VARIABLE):
            if variable not in dataset:
                raise KeyError(f"{path.name} is missing required variable {variable}")

        values = np.asarray(dataset[NO2_VARIABLE].squeeze().values, dtype="float64")
        raw_lat = np.asarray(dataset[LATITUDE_VARIABLE].squeeze().values, dtype="float64")
        raw_lon = np.asarray(dataset[LONGITUDE_VARIABLE].squeeze().values, dtype="float64")
        number_obs = (
            np.asarray(dataset[NUMBER_OBS_VARIABLE].squeeze().values, dtype="float64")
            if NUMBER_OBS_VARIABLE in dataset
            else None
        )

    lat, lon, values = regularize_grid(raw_lat, raw_lon, values, path)
    if number_obs is not None:
        _, _, number_obs = regularize_grid(raw_lat, raw_lon, number_obs, path)

    return {"lat": lat, "lon": lon, "no2": values, "number_obs": number_obs}


def regularize_grid(lat: Any, lon: Any, values: Any, path: Path, already_regular: bool = False) -> tuple[Any, Any, Any]:
    import numpy as np

    if values.ndim != 2:
        raise ValueError(f"{path.name} {NO2_VARIABLE} must reduce to a 2D grid; got shape {values.shape}")

    if not already_regular and lat.ndim == 2 and lon.ndim == 2:
        lat_from_columns = lat[:, 0]
        lon_from_rows = lon[0, :]
        if np.allclose(lat, lat_from_columns[:, None], equal_nan=True) and np.allclose(lon, lon_from_rows[None, :], equal_nan=True):
            lat = lat_from_columns
            lon = lon_from_rows
        else:
            raise ValueError(f"{path.name} uses curvilinear Latitude/Longitude arrays; regular grids are required")

    if lat.ndim != 1 or lon.ndim != 1:
        raise ValueError(f"{path.name} Latitude and Longitude must be 1D or reducible 2D arrays")

    if values.shape == (lon.size, lat.size):
        values = values.T
    if values.shape != (lat.size, lon.size):
        raise ValueError(
            f"{path.name} grid shape {values.shape} does not align with Latitude ({lat.size}) and Longitude ({lon.size})"
        )

    if lat[0] > lat[-1]:
        lat = lat[::-1]
        values = values[::-1, :]
    if lon[0] > lon[-1]:
        lon = lon[::-1]
        values = values[:, ::-1]

    return lat, lon, values


def sample_grid(lat: Any, lon: Any, values: Any, sample_lat: Any, sample_lon: Any) -> Any:
    import numpy as np

    x = np.asarray(sample_lon, dtype="float64")
    y = np.asarray(sample_lat, dtype="float64")
    grid_lon = lon
    if np.nanmin(grid_lon) >= 0 and np.nanmax(x) <= 180:
        x = np.where(x < 0, x + 360, x)

    lat_idx = np.searchsorted(lat, y, side="right") - 1
    lon_idx = np.searchsorted(grid_lon, x, side="right") - 1
    valid = (lat_idx >= 0) & (lon_idx >= 0) & (lat_idx < len(lat) - 1) & (lon_idx < len(grid_lon) - 1)

    output = np.full(y.shape, np.nan, dtype="float64")
    if not np.any(valid):
        return output

    i = lat_idx[valid]
    j = lon_idx[valid]
    y0 = lat[i]
    y1 = lat[i + 1]
    x0 = grid_lon[j]
    x1 = grid_lon[j + 1]
    q11 = values[i, j]
    q12 = values[i + 1, j]
    q21 = values[i, j + 1]
    q22 = values[i + 1, j + 1]
    finite = np.isfinite(q11) & np.isfinite(q12) & np.isfinite(q21) & np.isfinite(q22) & (y1 != y0) & (x1 != x0)

    weighted = np.full(i.shape, np.nan, dtype="float64")
    if np.any(finite):
        xw = (x[valid][finite] - x0[finite]) / (x1[finite] - x0[finite])
        yw = (y[valid][finite] - y0[finite]) / (y1[finite] - y0[finite])
        weighted[finite] = (
            q11[finite] * (1 - xw) * (1 - yw)
            + q21[finite] * xw * (1 - yw)
            + q12[finite] * (1 - xw) * yw
            + q22[finite] * xw * yw
        )

    output[valid] = weighted
    return output


def build_raw_dataset(
    no2_dir: Path,
    population_tif: Path,
    city_polygons: Path,
    country_polygons: Path,
    out_dir: Path,
    years: Iterable[int] | None = None,
    tile_min_zoom: int = DEFAULT_TILE_MIN_ZOOM,
    tile_max_zoom: int = DEFAULT_TILE_MAX_ZOOM,
    build_map_tiles: bool = True,
) -> dict[str, Any]:
    import numpy as np

    selected_years = normalize_years(years)
    year_set = set(selected_years) if selected_years is not None else None
    no2_files = filter_no2_files_for_years(detect_no2_files(no2_dir), selected_years)
    city_shapes = load_city_polygons(city_polygons)
    country_shapes = load_country_polygons(country_polygons)
    city_populations = extract_city_population(population_tif, city_shapes)
    country_populations = extract_city_population(population_tif, country_shapes)
    city_accumulators = {city.name: CityAccumulator(city=city) for city in city_populations}
    country_accumulators = {country.name: CityAccumulator(city=country) for country in country_populations}
    urban_threshold = URBAN_THRESHOLD_PEOPLE_PER_KM2
    map_pixels, map_pixel_indexes = build_map_pixel_accumulators(
        country_populations,
        MAP_TILE_VISUAL_DENSITY_THRESHOLD_PEOPLE_PER_KM2,
        include_city_name=False,
    )
    trend_accumulators: dict[int, dict[str, WeightedAccumulator]] = defaultdict(
        lambda: {season: WeightedAccumulator() for season in SEASONS}
    )

    for item in no2_files:
        grid = load_no2_grid(item.path)
        for country in country_populations:
            country_no2_values = accumulate_population_region(
                item=item,
                grid=grid,
                population_region=country,
                accumulator=country_accumulators[country.name],
                years=year_set,
            )
            if country.name in map_pixel_indexes:
                source_indexes, accumulator_indexes = map_pixel_indexes[country.name]
                map_no2_values = country_no2_values[source_indexes]
                map_valid = np.isfinite(map_no2_values)
                for accumulator_index, no2_column in zip(accumulator_indexes[map_valid], map_no2_values[map_valid], strict=False):
                    for season_year, season in season_keys_for_month(item.year, item.month):
                        if year_set is not None and season_year not in year_set:
                            continue
                        map_pixels[int(accumulator_index)].add(season_year, season, float(no2_column))

        for city in city_populations:
            accumulate_population_region(
                item=item,
                grid=grid,
                population_region=city,
                accumulator=city_accumulators[city.name],
                trend_accumulators=trend_accumulators,
                years=year_set,
            )

    cities_pwe = build_cities_pwe(city_accumulators)
    country_pwe = build_country_pwe(country_accumulators, urban_threshold)
    health_impact = build_health_impact(cities_pwe)
    seasonal_trend = build_seasonal_trend(trend_accumulators)
    summary = build_summary(
        cities_pwe=cities_pwe,
        country_pwe=country_pwe,
        seasonal_trend=seasonal_trend,
        coverage=coverage_metadata(no2_files, selected_years),
        population_tif=population_tif,
        city_polygons=city_polygons,
        country_polygons=country_polygons,
        no2_files=no2_files,
    )

    write_dataset_cache(
        out_dir=out_dir,
        country_pwe=country_pwe,
        cities_pwe=cities_pwe,
        health_impact=health_impact,
        seasonal_trend=seasonal_trend,
        summary=summary,
    )

    map_tile_metadata = None
    if build_map_tiles:
        map_tile_metadata = write_map_tile_cache(
            out_dir=out_dir,
            pixels=map_pixels,
            min_zoom=tile_min_zoom,
            max_zoom=tile_max_zoom,
            urban_threshold_people_per_km2=urban_threshold,
            visual_density_threshold_people_per_km2=MAP_TILE_VISUAL_DENSITY_THRESHOLD_PEOPLE_PER_KM2,
        )

    return {
        "country_pwe": country_pwe,
        "cities_pwe": cities_pwe,
        "health_impact": health_impact,
        "seasonal_trend": seasonal_trend,
        "summary": summary,
        "map_tile_metadata": map_tile_metadata,
    }


def accumulate_population_region(
    item: No2File,
    grid: Mapping[str, Any],
    population_region: CityPopulation,
    accumulator: CityAccumulator,
    trend_accumulators: dict[int, dict[str, WeightedAccumulator]] | None = None,
    years: set[int] | None = None,
) -> Any:
    import numpy as np

    season_keys = tuple(
        (season_year, season)
        for season_year, season in season_keys_for_month(item.year, item.month)
        if years is None or season_year in years
    )
    if not season_keys:
        return np.full(population_region.population.shape, np.nan, dtype="float64")

    no2_values = sample_grid(grid["lat"], grid["lon"], grid["no2"], population_region.lat, population_region.lon)
    valid = np.isfinite(no2_values) & np.isfinite(population_region.population) & (population_region.population > 0)
    if not np.any(valid):
        return no2_values

    weighted_no2 = no2_values[valid] * population_region.population[valid]
    numerator = float(np.sum(weighted_no2))
    denominator = float(np.sum(population_region.population[valid]))
    coverage = denominator / population_region.population_total if population_region.population_total > 0 else 0.0
    accumulator.monthly_coverages.append(coverage)

    if grid["number_obs"] is not None:
        obs_values = sample_grid(grid["lat"], grid["lon"], grid["number_obs"], population_region.lat, population_region.lon)
        obs_valid = obs_values[valid]
        if np.any(np.isfinite(obs_valid)):
            accumulator.monthly_number_obs.append(float(np.nanmean(obs_valid)))

    for season_year, season in season_keys:
        accumulator.seasons[season].add(numerator, denominator)
        if trend_accumulators is not None:
            trend_accumulators[season_year][season].add(numerator, denominator)

    return no2_values


def build_map_pixel_accumulators(
    city_populations: Iterable[CityPopulation],
    minimum_density_people_per_km2: float,
    include_city_name: bool = True,
) -> tuple[list[MapPixelAccumulator], dict[str, tuple[Any, Any]]]:
    import numpy as np

    pixels: list[MapPixelAccumulator] = []
    indexes_by_city: dict[str, tuple[Any, Any]] = {}

    for city in city_populations:
        if city.west is None or city.south is None or city.east is None or city.north is None or city.density_people_per_km2 is None:
            continue

        population = np.asarray(city.population, dtype="float64")
        density = np.asarray(city.density_people_per_km2, dtype="float64")
        visual = np.isfinite(population) & (population > 0) & np.isfinite(density) & (density >= minimum_density_people_per_km2)
        source_indexes = np.nonzero(visual)[0]
        if source_indexes.size == 0:
            continue

        accumulator_indexes = []
        lon = np.asarray(city.lon, dtype="float64")
        lat = np.asarray(city.lat, dtype="float64")
        west = np.asarray(city.west, dtype="float64")
        south = np.asarray(city.south, dtype="float64")
        east = np.asarray(city.east, dtype="float64")
        north = np.asarray(city.north, dtype="float64")

        for source_index in source_indexes:
            accumulator_indexes.append(len(pixels))
            pixels.append(
                MapPixelAccumulator(
                    city=city.name if include_city_name else "",
                    country=city.country,
                    lon=float(lon[source_index]),
                    lat=float(lat[source_index]),
                    west=float(west[source_index]),
                    south=float(south[source_index]),
                    east=float(east[source_index]),
                    north=float(north[source_index]),
                    population_count=float(population[source_index]),
                    density_people_per_km2=float(density[source_index]),
                )
            )

        indexes_by_city[city.name] = (source_indexes, np.asarray(accumulator_indexes, dtype="int64"))

    return pixels, indexes_by_city


def write_map_tile_cache(
    out_dir: Path,
    pixels: Iterable[MapPixelAccumulator],
    min_zoom: int,
    max_zoom: int,
    urban_threshold_people_per_km2: float,
    visual_density_threshold_people_per_km2: float,
) -> dict[str, Any]:
    rows = build_map_pixel_rows(pixels)
    if not rows:
        raise ValueError("No positive NO2/population pixels were available for map tile generation")

    import mercantile
    from mapbox_vector_tile import encode

    tile_parent = out_dir / "map_tiles"
    target_root = tile_parent / "no2"
    temp_root = tile_parent / "no2.tmp"
    if temp_root.exists():
        shutil.rmtree(temp_root)
    temp_root.mkdir(parents=True, exist_ok=True)

    grouped_features: dict[tuple[str, int, int, int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        for zoom in range(min_zoom, max_zoom + 1):
            for tile in mercantile.tiles(row["west"], row["south"], row["east"], row["north"], [zoom]):
                grouped_features[(row["season"], row["year"], zoom, tile.x, tile.y)].append(row)

    for (season, year, zoom, x, y), tile_rows in grouped_features.items():
        bounds = mercantile.bounds(x, y, zoom)
        features = []
        for row in tile_rows:
            west = max(float(row["west"]), bounds.west)
            south = max(float(row["south"]), bounds.south)
            east = min(float(row["east"]), bounds.east)
            north = min(float(row["north"]), bounds.north)
            if east <= west or north <= south:
                continue
            features.append(
                {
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
                    "properties": {
                        "lon": row["lon"],
                        "lat": row["lat"],
                        "season": season,
                        "year": year,
                        "city": row["city"],
                        "country": row["country"],
                        "no2_column_molec_cm2": row["no2_column_molec_cm2"],
                        "population_count": row["population_count"],
                        "density_people_per_km2": row["density_people_per_km2"],
                        "pixel_exposure": row["pixel_exposure"],
                        "log10_pixel_exposure": row["log10_pixel_exposure"],
                        "npwei": row["npwei"],
                    },
                }
            )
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

    metadata = build_map_tile_metadata(
        rows,
        min_zoom,
        max_zoom,
        urban_threshold_people_per_km2,
        visual_density_threshold_people_per_km2,
    )
    write_json(temp_root / "metadata.json", metadata)

    if target_root.exists():
        shutil.rmtree(target_root)
    temp_root.rename(target_root)
    return metadata


def build_map_pixel_rows(pixels: Iterable[MapPixelAccumulator]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    indexes_by_group: dict[tuple[int, str], list[int]] = defaultdict(list)

    for pixel in pixels:
        for key, count in pixel.count_by_key.items():
            if count <= 0:
                continue
            year, season = key
            no2_column = pixel.no2_sum_by_key[key] / count
            pixel_exposure = no2_column * pixel.population_count
            if not math.isfinite(pixel_exposure) or pixel_exposure <= 0:
                continue

            row = {
                "city": pixel.city,
                "country": pixel.country,
                "lon": pixel.lon,
                "lat": pixel.lat,
                "west": pixel.west,
                "south": pixel.south,
                "east": pixel.east,
                "north": pixel.north,
                "season": season,
                "year": year,
                "no2_column_molec_cm2": no2_column,
                "population_count": pixel.population_count,
                "density_people_per_km2": pixel.density_people_per_km2,
                "pixel_exposure": pixel_exposure,
                "log10_pixel_exposure": math.log10(pixel_exposure),
                "npwei": 0,
            }
            indexes_by_group[(year, season)].append(len(rows))
            rows.append(row)

    for indexes in indexes_by_group.values():
        values = {str(index): rows[index]["log10_pixel_exposure"] for index in indexes}
        scores = normalize_scores(values)
        for index in indexes:
            rows[index]["npwei"] = scores[str(index)]

    return rows


def build_map_tile_metadata(
    rows: list[dict[str, Any]],
    min_zoom: int,
    max_zoom: int,
    urban_threshold_people_per_km2: float,
    visual_density_threshold_people_per_km2: float,
) -> dict[str, Any]:
    feature_counts: dict[str, int] = defaultdict(int)
    for row in rows:
        feature_counts[f"{row['season']}:{row['year']}"] += 1

    return {
        "availableYears": sorted({int(row["year"]) for row in rows}),
        "availableSeasons": [season for season in SEASONS if any(row["season"] == season for row in rows)],
        "tileUrlTemplate": MAP_TILE_URL_TEMPLATE,
        "bounds": [
            min(float(row["west"]) for row in rows),
            min(float(row["south"]) for row in rows),
            max(float(row["east"]) for row in rows),
            max(float(row["north"]) for row in rows),
        ],
        "minzoom": min_zoom,
        "maxzoom": max_zoom,
        "layerName": MAP_TILE_LAYER_NAME,
        "valueField": MAP_TILE_VALUE_FIELD,
        "no2Column": numeric_range(rows, "no2_column_molec_cm2"),
        "populationCount": numeric_range(rows, "population_count"),
        "pixelExposure": numeric_range(rows, "pixel_exposure"),
        "log10PixelExposure": numeric_range(rows, "log10_pixel_exposure"),
        "rangesBySeasonYear": numeric_ranges_by_season_year(rows),
        "displayLog10PixelExposure": quantile_range(rows, "log10_pixel_exposure", *MAP_TILE_DISPLAY_QUANTILES),
        "displayRangesBySeasonYear": display_ranges_by_season_year(rows),
        "displayQuantiles": {
            "field": "log10_pixel_exposure",
            "lower": MAP_TILE_DISPLAY_QUANTILES[0],
            "upper": MAP_TILE_DISPLAY_QUANTILES[1],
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
        "urbanThresholdPeoplePerKm2": urban_threshold_people_per_km2,
        "visualDensityThresholdPeoplePerKm2": visual_density_threshold_people_per_km2,
        "visualPixelExposureMin": 0.0,
        "visualPixelExposureThreshold": {
            "field": "pixel_exposure",
            "minExclusive": 0.0,
        },
        "source": "raw_no2_population_country_boundary",
        "featureCounts": dict(sorted(feature_counts.items())),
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
                "log10PixelExposure": quantile_range(
                    group_rows,
                    "log10_pixel_exposure",
                    *MAP_TILE_DISPLAY_QUANTILES,
                )
            }
    return output


def quantile_range(rows: Iterable[Mapping[str, Any]], field: str, lower_quantile: float, upper_quantile: float) -> dict[str, float]:
    values = sorted(float(row[field]) for row in rows if is_finite_number(row.get(field)))
    if not values:
        raise ValueError(f"No finite values are available for {field}")
    lower = quantile(values, lower_quantile)
    upper = quantile(values, upper_quantile)
    return {
        "min": lower,
        "max": upper,
        "p02": lower,
        "p98": upper,
    }


def quantile(sorted_values: list[float], percentile: float) -> float:
    if not sorted_values:
        raise ValueError("At least one value is required to compute a quantile")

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


def build_cities_pwe(city_accumulators: Mapping[str, CityAccumulator]) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    missing: list[str] = []

    for name, accumulator in city_accumulators.items():
        season_values = {season: accumulator.seasons[season].value() for season in SEASONS}
        if any(value is None for value in season_values.values()):
            missing.append(name)
            continue

        city = accumulator.city
        rows[name] = {
            "lon": city.centroid_lon,
            "lat": city.centroid_lat,
            "country": city.country,
            "DJF_pwe": season_values["DJF"],
            "JJA_pwe": season_values["JJA"],
            "Annual_pwe": season_values["Annual"],
            "urban_pop": city.population_total / 1_000_000,
            "population_total": city.population_total,
            "coverage_fraction_mean": mean_or_none(accumulator.monthly_coverages),
            "number_obs_mean": mean_or_none(accumulator.monthly_number_obs),
        }

    if missing:
        raise ValueError(
            "No valid NO2/population overlap was available for every required season in city polygon(s): "
            f"{', '.join(missing[:10])}"
        )

    for season in SEASONS:
        scores = normalize_scores({name: float(row[f"{season}_pwe"]) for name, row in rows.items()})
        for name, score in scores.items():
            rows[name][f"{season}_npwei"] = score

    return rows


def build_country_pwe(
    country_accumulators: Mapping[str, CityAccumulator],
    urban_threshold_people_per_km2: float,
) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    missing: list[str] = []

    for name, accumulator in country_accumulators.items():
        season_values = {season: accumulator.seasons[season].value() for season in SEASONS}
        if any(value is None for value in season_values.values()):
            missing.append(name)
            continue

        country = accumulator.city
        rows[name] = {
            "DJF": season_values["DJF"],
            "JJA": season_values["JJA"],
            "Annual": season_values["Annual"],
            "urban_population_millions": country.population_total_above_density(urban_threshold_people_per_km2) / 1_000_000,
            "total_population_millions": country.population_total / 1_000_000,
            "coverage_fraction_mean": mean_or_none(accumulator.monthly_coverages),
            "number_obs_mean": mean_or_none(accumulator.monthly_number_obs),
        }

    if missing:
        raise ValueError(
            "No valid NO2/population overlap was available for every required season in country polygon(s): "
            f"{', '.join(missing[:10])}"
        )

    for season in SEASONS:
        scores = normalize_scores({name: float(row[season]) for name, row in rows.items()})
        for name, score in scores.items():
            rows[name][f"{season}_npwei"] = score

    return rows


def build_health_impact(cities_pwe: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    health: dict[str, dict[str, Any]] = {}

    for season in SEASONS:
        npwei_key = f"{season}_npwei"
        tier_populations = {str(tier["label"]): 0.0 for tier in RISK_TIERS}
        country_totals: dict[str, WeightedAccumulator] = defaultdict(WeightedAccumulator)
        high_risk_cities = []
        total_population = 0.0
        weighted_npwei = 0.0

        for city, row in cities_pwe.items():
            npwei = int(row[npwei_key])
            population = float(row["urban_pop"])
            risk = get_risk_tier(npwei)
            tier_populations[str(risk["label"])] += population
            total_population += population
            weighted_npwei += npwei * population
            country_totals[str(row["country"])].add(npwei * population, population)
            if npwei >= 60:
                high_risk_cities.append({"city": city, "npwei": npwei, "country": row["country"]})

        country_scores = {
            country: round(accumulator.value() or 0)
            for country, accumulator in country_totals.items()
        }
        high_risk_countries = [
            {"country": country, "npwei": score}
            for country, score in sorted(country_scores.items(), key=lambda item: item[1], reverse=True)
            if score >= 60
        ]
        high_risk_population = tier_populations["High"] + tier_populations["Very High"]
        wa_npwei = round(weighted_npwei / total_population) if total_population else 0

        health[season] = {
            "wa_npwei": wa_npwei,
            "wa_risk_tier": get_risk_tier(wa_npwei)["label"],
            "tier_populations_millions": tier_populations,
            "high_risk_population_millions": high_risk_population,
            "high_risk_pct_urban": (high_risk_population / total_population) * 100 if total_population else 0,
            "high_risk_countries": high_risk_countries,
            "n_high_risk_countries": len(high_risk_countries),
            "high_risk_cities": sorted(high_risk_cities, key=lambda item: item["npwei"], reverse=True),
        }

    return health


def build_seasonal_trend(trend_accumulators: Mapping[int, Mapping[str, WeightedAccumulator]]) -> dict[str, dict[str, float | None]]:
    return {
        str(year): {season: trend_accumulators[year][season].value() for season in SEASONS}
        for year in sorted(trend_accumulators)
    }


def build_summary(
    cities_pwe: Mapping[str, Mapping[str, Any]],
    country_pwe: Mapping[str, Mapping[str, Any]],
    seasonal_trend: Mapping[str, Mapping[str, float | None]],
    coverage: Mapping[str, Any],
    population_tif: Path,
    city_polygons: Path,
    country_polygons: Path,
    no2_files: Iterable[No2File],
) -> dict[str, Any]:
    total_urban_population = sum(float(row["population_total"]) for row in cities_pwe.values())
    total_country_population = sum(float(row.get("total_population_millions") or 0) for row in country_pwe.values()) * 1_000_000

    def weighted_city_pwe(season: str) -> float | None:
        denominator = sum(float(row["urban_pop"]) for row in cities_pwe.values())
        if denominator <= 0:
            return None
        return sum(float(row[f"{season}_pwe"]) * float(row["urban_pop"]) for row in cities_pwe.values()) / denominator

    no2_file_list = list(no2_files)
    generated_at = datetime.now(timezone.utc).isoformat()

    return {
        "wa_pwe_djf": weighted_city_pwe("DJF"),
        "wa_pwe_jja": weighted_city_pwe("JJA"),
        "wa_pwe_annual": weighted_city_pwe("Annual"),
        "years_covered": coverage["years_covered"],
        "months_by_year": coverage["months_by_year"],
        "partial_years": coverage["partial_years"],
        "urban_threshold_people_per_km2": URBAN_THRESHOLD_PEOPLE_PER_KM2,
        "total_urban_population": total_urban_population,
        "total_population": total_country_population or total_urban_population,
        "country_total_population": total_country_population or None,
        "no2_units": NO2_UNITS,
        "no2_variable": NO2_VARIABLE,
        "population_source": POPULATION_SOURCE,
        "population_raster": population_tif.name,
        "city_polygons": str(city_polygons),
        "country_polygons": str(country_polygons),
        "source_metadata": {
            "no2_file_count": len(no2_file_list),
            "no2_first_file": no2_file_list[0].path.name if no2_file_list else None,
            "no2_last_file": no2_file_list[-1].path.name if no2_file_list else None,
            "population_raster": str(population_tif),
            "city_polygons": str(city_polygons),
            "country_polygons": str(country_polygons),
        },
        "formula": "PWE = sum(NO2_i * Pop_i) / sum(Pop_i)",
        "npwei_formula": "NPWEI = ((PWE - PWEmin) / (PWEmax - PWEmin)) * 100",
        "normalization_scope": "per season and per collection",
        "runtime_source": "cached JSON generated by scripts/build_raw_dataset.py",
        "generated_at": generated_at,
        "seasonal_trend": seasonal_trend,
    }


def write_dataset_cache(
    out_dir: Path,
    country_pwe: Mapping[str, Any],
    cities_pwe: Mapping[str, Any],
    health_impact: Mapping[str, Any],
    seasonal_trend: Mapping[str, Any],
    summary: Mapping[str, Any],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        write_json(tmp_dir / "country_pwe.json", country_pwe)
        write_json(tmp_dir / "cities_pwe.json", cities_pwe)
        write_json(tmp_dir / "health_impact.json", health_impact)
        write_json(tmp_dir / "seasonal_trend.json", seasonal_trend)
        write_json(tmp_dir / "summary.json", summary)

        for filename in ("cities_pwe.json", "health_impact.json", "seasonal_trend.json", "summary.json", "country_pwe.json"):
            shutil.copyfile(tmp_dir / filename, out_dir / filename)


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, allow_nan=False), encoding="utf-8")


def mean_or_none(values: Iterable[float]) -> float | None:
    values_list = [value for value in values if math.isfinite(value)]
    if not values_list:
        return None
    return sum(values_list) / len(values_list)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build cached JSON from raw HAQ TROPOMI NO2 and GPW population files.")
    parser.add_argument("--no2-dir", required=True, type=Path, help="Folder containing HAQ monthly .nc4 files.")
    parser.add_argument("--population-tif", required=True, type=Path, help="Path to gpw-v4-population-count_2020.tif.")
    parser.add_argument("--city-polygons", required=True, type=Path, help="GeoJSON FeatureCollection with city polygons.")
    parser.add_argument("--country-polygons", required=True, type=Path, help="GeoJSON FeatureCollection with country polygons.")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR, type=Path, help="Output cache directory.")
    parser.add_argument("--years", nargs="+", type=int, help="Output years to generate, e.g. --years 2020 2021 2022 2023 2024 2025.")
    parser.add_argument("--tile-min-zoom", default=DEFAULT_TILE_MIN_ZOOM, type=int, help="Minimum vector tile zoom to precompute.")
    parser.add_argument("--tile-max-zoom", default=DEFAULT_TILE_MAX_ZOOM, type=int, help="Maximum vector tile zoom to precompute.")
    parser.add_argument("--skip-map-tiles", action="store_true", help="Only rebuild JSON summary files; do not write MVT map tiles.")
    args = parser.parse_args()
    if args.tile_min_zoom > args.tile_max_zoom:
        raise ValueError("--tile-min-zoom must be less than or equal to --tile-max-zoom")

    build_raw_dataset(
        no2_dir=args.no2_dir,
        population_tif=args.population_tif,
        city_polygons=args.city_polygons,
        country_polygons=args.country_polygons,
        out_dir=args.out_dir,
        years=args.years,
        tile_min_zoom=args.tile_min_zoom,
        tile_max_zoom=args.tile_max_zoom,
        build_map_tiles=not args.skip_map_tiles,
    )
    print(f"Wrote raw-derived dataset cache to {args.out_dir}")


if __name__ == "__main__":
    main()
