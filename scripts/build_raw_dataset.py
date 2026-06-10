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
DEFAULT_COUNTRY_CACHE = DEFAULT_OUT_DIR / "country_pwe.json"
SEASONS = ("Annual", "DJF", "JJA")
CITY_NAME_FIELDS = ("city", "City", "CITY", "name", "Name", "NAME", "city_name", "CITY_NAME", "urban_area", "URBAN_AREA")
COUNTRY_FIELDS = ("country", "Country", "COUNTRY", "adm0_name", "ADM0_NAME", "admin", "ADMIN", "nation", "NATION")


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

    @property
    def population_total(self) -> float:
        return float(self.population.sum())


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


def coverage_metadata(files: Iterable[No2File]) -> dict[str, Any]:
    months_by_year: dict[int, set[int]] = defaultdict(set)
    for item in files:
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
            if lonlat_transformer is not None:
                lon, lat = lonlat_transformer.transform(lon, lat)
                lon = np.asarray(lon, dtype="float64")
                lat = np.asarray(lat, dtype="float64")

            centroid = city.geometry.centroid
            rows.append(
                CityPopulation(
                    name=city.name,
                    country=city.country,
                    centroid_lon=float(centroid.x),
                    centroid_lat=float(centroid.y),
                    lon=lon,
                    lat=lat,
                    population=values[valid],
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


def build_raw_dataset(no2_dir: Path, population_tif: Path, city_polygons: Path, out_dir: Path) -> dict[str, Any]:
    import numpy as np

    no2_files = detect_no2_files(no2_dir)
    city_shapes = load_city_polygons(city_polygons)
    city_populations = extract_city_population(population_tif, city_shapes)
    city_accumulators = {city.name: CityAccumulator(city=city) for city in city_populations}
    trend_accumulators: dict[int, dict[str, WeightedAccumulator]] = defaultdict(
        lambda: {season: WeightedAccumulator() for season in SEASONS}
    )

    for item in no2_files:
        grid = load_no2_grid(item.path)
        for city in city_populations:
            no2_values = sample_grid(grid["lat"], grid["lon"], grid["no2"], city.lat, city.lon)
            valid = np.isfinite(no2_values) & np.isfinite(city.population) & (city.population > 0)
            if not np.any(valid):
                continue

            weighted_no2 = no2_values[valid] * city.population[valid]
            numerator = float(np.sum(weighted_no2))
            denominator = float(np.sum(city.population[valid]))
            coverage = denominator / city.population_total if city.population_total > 0 else 0.0
            city_accumulators[city.name].monthly_coverages.append(coverage)

            if grid["number_obs"] is not None:
                obs_values = sample_grid(grid["lat"], grid["lon"], grid["number_obs"], city.lat, city.lon)
                obs_valid = obs_values[valid]
                if np.any(np.isfinite(obs_valid)):
                    city_accumulators[city.name].monthly_number_obs.append(float(np.nanmean(obs_valid)))

            for season in seasons_for_month(item.month):
                city_accumulators[city.name].seasons[season].add(numerator, denominator)
                trend_accumulators[item.year][season].add(numerator, denominator)

    cities_pwe = build_cities_pwe(city_accumulators)
    health_impact = build_health_impact(cities_pwe)
    seasonal_trend = build_seasonal_trend(trend_accumulators)
    summary = build_summary(cities_pwe, seasonal_trend, coverage_metadata(no2_files), population_tif, city_polygons)

    write_dataset_cache(
        out_dir=out_dir,
        cities_pwe=cities_pwe,
        health_impact=health_impact,
        seasonal_trend=seasonal_trend,
        summary=summary,
    )

    return {
        "cities_pwe": cities_pwe,
        "health_impact": health_impact,
        "seasonal_trend": seasonal_trend,
        "summary": summary,
    }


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
    seasonal_trend: Mapping[str, Mapping[str, float | None]],
    coverage: Mapping[str, Any],
    population_tif: Path,
    city_polygons: Path,
) -> dict[str, Any]:
    total_population = sum(float(row["population_total"]) for row in cities_pwe.values())

    def weighted_city_pwe(season: str) -> float | None:
        denominator = sum(float(row["urban_pop"]) for row in cities_pwe.values())
        if denominator <= 0:
            return None
        return sum(float(row[f"{season}_pwe"]) * float(row["urban_pop"]) for row in cities_pwe.values()) / denominator

    return {
        "wa_pwe_djf": weighted_city_pwe("DJF"),
        "wa_pwe_jja": weighted_city_pwe("JJA"),
        "wa_pwe_annual": weighted_city_pwe("Annual"),
        "years_covered": coverage["years_covered"],
        "months_by_year": coverage["months_by_year"],
        "partial_years": coverage["partial_years"],
        "urban_threshold_people_per_km2": 50,
        "total_urban_population": total_population,
        "total_population": total_population,
        "no2_units": NO2_UNITS,
        "no2_variable": NO2_VARIABLE,
        "population_source": POPULATION_SOURCE,
        "population_raster": population_tif.name,
        "city_polygons": str(city_polygons),
        "formula": "PWE = sum(NO2_i * Pop_i) / sum(Pop_i)",
        "npwei_formula": "NPWEI = ((PWE - PWEmin) / (PWEmax - PWEmin)) * 100",
        "normalization_scope": "per season and per collection",
        "runtime_source": "cached JSON generated by scripts/build_raw_dataset.py",
        "seasonal_trend": seasonal_trend,
    }


def write_dataset_cache(
    out_dir: Path,
    cities_pwe: Mapping[str, Any],
    health_impact: Mapping[str, Any],
    seasonal_trend: Mapping[str, Any],
    summary: Mapping[str, Any],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    country_source = out_dir / "country_pwe.json"
    if not country_source.exists():
        country_source = DEFAULT_COUNTRY_CACHE
    if not country_source.exists():
        raise FileNotFoundError(
            "country_pwe.json must already exist in the output directory or backend app/dataset_cache; "
            "country PWE remains sourced from the existing JSON cache for this pass"
        )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        write_json(tmp_dir / "cities_pwe.json", cities_pwe)
        write_json(tmp_dir / "health_impact.json", health_impact)
        write_json(tmp_dir / "seasonal_trend.json", seasonal_trend)
        write_json(tmp_dir / "summary.json", summary)
        shutil.copyfile(country_source, tmp_dir / "country_pwe.json")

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
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR, type=Path, help="Output cache directory.")
    args = parser.parse_args()

    build_raw_dataset(
        no2_dir=args.no2_dir,
        population_tif=args.population_tif,
        city_polygons=args.city_polygons,
        out_dir=args.out_dir,
    )
    print(f"Wrote raw-derived dataset cache to {args.out_dir}")


if __name__ == "__main__":
    main()
