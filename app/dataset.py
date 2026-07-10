from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import mean
from typing import Any, Iterable, Literal, Mapping

WebDataSeason = Literal["Annual", "DJF", "JJA"]
ApiSeason = Literal["all", "dry", "wet"]

DATASET_DIR = Path(__file__).resolve().parent / "dataset_cache"

DATASET_FILES = {
    "country-pwe": "country_pwe.json",
    "cities-pwe": "cities_pwe.json",
    "health-impact": "health_impact.json",
    "summary": "summary.json",
    "seasonal-trend": "seasonal_trend.json",
}

WEB_DATA_SEASONS: tuple[WebDataSeason, ...] = ("Annual", "DJF", "JJA")
FALLBACK_YEARS = [2020, 2021, 2022, 2023, 2024]

RISK_TIERS = [
    {"label": "Very High", "min": 80, "color": "#ef4444", "tone": "very-high"},
    {"label": "High", "min": 60, "color": "#f97316", "tone": "high"},
    {"label": "Moderate", "min": 40, "color": "#eab308", "tone": "moderate"},
    {"label": "Low", "min": 20, "color": "#84cc16", "tone": "low"},
    {"label": "Minimal", "min": 0, "color": "#22c55e", "tone": "minimal"},
]

RISK_LABEL_ALIASES = {
    "Critical": "Very High",
    "Elevated": "Low",
    "Severe": "Very High",
    "Severe/Critical": "Very High",
}

RISK_TONE_ALIASES = {
    "critical": "very-high",
    "elevated": "low",
    "severe": "very-high",
}

COUNTRY_META = {
    "Benin": {"id": "ben", "iso3": "BEN", "region": "Gulf of Guinea", "centroid": (2.3, 9.33)},
    "Burkina Faso": {"id": "bfa", "iso3": "BFA", "region": "Sahel", "centroid": (-1.56, 12.24)},
    "Cote d'Ivoire": {"id": "civ", "iso3": "CIV", "region": "Mano-Gulf", "centroid": (-5.55, 7.54)},
    "Côte d'Ivoire": {"id": "civ", "iso3": "CIV", "region": "Mano-Gulf", "centroid": (-5.55, 7.54)},
    "Gambia": {"id": "gmb", "iso3": "GMB", "region": "Sahel Atlantic", "centroid": (-15.31, 13.44)},
    "Ghana": {"id": "gha", "iso3": "GHA", "region": "Gulf of Guinea", "centroid": (-1.02, 7.95)},
    "Guinea": {"id": "gin", "iso3": "GIN", "region": "Mano River", "centroid": (-10.94, 10.44)},
    "Guinea-Bissau": {"id": "gnb", "iso3": "GNB", "region": "Mano River", "centroid": (-15.18, 11.8)},
    "Liberia": {"id": "lbr", "iso3": "LBR", "region": "Mano River", "centroid": (-9.43, 6.43)},
    "Mali": {"id": "mli", "iso3": "MLI", "region": "Sahel", "centroid": (-3.99, 17.57)},
    "Mauritania": {"id": "mrt", "iso3": "MRT", "region": "Sahel Atlantic", "centroid": (-10.94, 20.26)},
    "Niger": {"id": "ner", "iso3": "NER", "region": "Sahel", "centroid": (8.08, 17.61)},
    "Nigeria": {"id": "nga", "iso3": "NGA", "region": "Gulf of Guinea", "centroid": (8.67, 9.08)},
    "Senegal": {"id": "sen", "iso3": "SEN", "region": "Sahel Atlantic", "centroid": (-14.45, 14.5)},
    "Sierra Leone": {"id": "sle", "iso3": "SLE", "region": "Mano River", "centroid": (-11.78, 8.46)},
    "Togo": {"id": "tgo", "iso3": "TGO", "region": "Gulf of Guinea", "centroid": (0.82, 8.62)},
}


@dataclass(frozen=True)
class Country:
    id: str
    iso3: str
    name: str
    region: str
    population: int
    centroid: tuple[float, float]
    baseline_no2: float


@dataclass(frozen=True)
class City:
    id: str
    name: str
    country_id: str
    population: int
    coordinates: tuple[float, float]


@lru_cache(maxsize=1)
def load_dataset() -> dict[str, Any]:
    dataset: dict[str, Any] = {}
    missing = []

    for key, filename in DATASET_FILES.items():
        path = DATASET_DIR / filename
        if not path.exists():
            missing.append(filename)
            continue
        with path.open("r", encoding="utf-8") as handle:
            dataset[key] = json.load(handle)

    if missing:
        missing_list = ", ".join(missing)
        raise FileNotFoundError(f"Missing cached dataset file(s): {missing_list}")

    dataset["health-impact"] = canonicalize_health_impact(dataset["health-impact"])

    return dataset


def clear_dataset_cache() -> None:
    load_dataset.cache_clear()
    country_npwei_by_season.cache_clear()
    city_npwei_by_season.cache_clear()


def raw_dataset(dataset_key: str) -> Any:
    return load_dataset()[dataset_key]


def country_pwe() -> dict[str, dict[str, float | None]]:
    return raw_dataset("country-pwe")


def cities_pwe() -> dict[str, dict[str, float | str]]:
    return raw_dataset("cities-pwe")


def health_impact() -> dict[WebDataSeason, dict[str, Any]]:
    return raw_dataset("health-impact")


def summary() -> dict[str, Any]:
    return raw_dataset("summary")


def seasonal_trend() -> dict[str, dict[WebDataSeason, float]]:
    return raw_dataset("seasonal-trend")


def years() -> list[int]:
    covered_years = summary().get("years_covered")
    if isinstance(covered_years, list):
        parsed_years = sorted({int(year) for year in covered_years if isinstance(year, int)})
        if parsed_years:
            return parsed_years
    return FALLBACK_YEARS


def countries() -> list[Country]:
    rows: list[Country] = []
    for name, value in country_pwe().items():
        meta = COUNTRY_META.get(name, {"id": slug_id(name), "iso3": slug_id(name).upper()[:3], "region": "West Africa", "centroid": (0.0, 0.0)})
        population_millions = value.get("total_population_millions") or value.get("urban_population_millions") or 0
        rows.append(
            Country(
                id=str(meta["id"]),
                iso3=str(meta["iso3"]),
                name=name,
                region=str(meta["region"]),
                population=round(float(population_millions) * 1_000_000),
                centroid=meta["centroid"],  # type: ignore[arg-type]
                baseline_no2=round(pwe_to_column(float(value["Annual"])), 2),
            )
        )
    return sorted(rows, key=lambda country: country.name)


def cities() -> list[City]:
    rows: list[City] = []
    for name, value in cities_pwe().items():
        country_name = str(value["country"])
        country_id = country_name_to_id(country_name)
        rows.append(
            City(
                id=slug_id(name),
                name=name,
                country_id=country_id,
                population=round(float(value["urban_pop"]) * 1_000_000),
                coordinates=(float(value["lon"]), float(value["lat"])),
            )
        )
    return sorted(rows, key=lambda city: city.name)


def country_name_to_id(country_name: str) -> str:
    return str(COUNTRY_META.get(country_name, {"id": slug_id(country_name)})["id"])


def country_id_to_name(country_id: str) -> str | None:
    if country_id == "all":
        return None
    for name in country_pwe().keys():
        if country_name_to_id(name) == country_id:
            return name
    return None


def selected_country_names(country_id: str) -> list[str]:
    country_name = country_id_to_name(country_id)
    if country_id == "all":
        return list(country_pwe().keys())
    return [country_name] if country_name else []


def season_to_web_data(season: ApiSeason) -> WebDataSeason:
    normalized = str(season).lower()
    if normalized in {"dry", "djf"}:
        return "DJF"
    if normalized in {"wet", "jja"}:
        return "JJA"
    return "Annual"


def season_for_month(month: int) -> Literal["dry", "wet"]:
    return "dry" if month <= 4 or month >= 11 else "wet"


def normalize_scores(values_by_name: Mapping[str, float]) -> dict[str, int]:
    values = list(values_by_name.values())
    minimum = min(values)
    maximum = max(values)
    span = maximum - minimum
    if span == 0:
        return {name: 0 for name in values_by_name}
    return {name: round(((value - minimum) / span) * 100) for name, value in values_by_name.items()}


@lru_cache(maxsize=1)
def country_npwei_by_season() -> dict[WebDataSeason, dict[str, int]]:
    return {
        season: normalize_scores({name: float(values[season]) for name, values in country_pwe().items()})
        for season in WEB_DATA_SEASONS
    }


@lru_cache(maxsize=1)
def city_npwei_by_season() -> dict[WebDataSeason, dict[str, int]]:
    return {
        season: normalize_scores({name: float(values[f"{season}_pwe"]) for name, values in cities_pwe().items()})
        for season in WEB_DATA_SEASONS
    }


def get_risk_tier(score: float) -> dict[str, str | int]:
    return next((tier for tier in RISK_TIERS if score >= int(tier["min"])), RISK_TIERS[-1])


def canonical_risk_label(label: str) -> str:
    return RISK_LABEL_ALIASES.get(label, label)


def canonical_risk_tone(tone: str) -> str:
    return RISK_TONE_ALIASES.get(tone, tone)


def canonicalize_health_impact(health: Mapping[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = deepcopy(dict(health))

    for season, summary in list(normalized.items()):
        if not isinstance(summary, dict):
            continue

        if "wa_risk_tier" in summary:
            summary["wa_risk_tier"] = canonical_risk_label(str(summary["wa_risk_tier"]))

        tier_populations = summary.get("tier_populations_millions")
        if isinstance(tier_populations, dict):
            canonical_tiers = {str(tier["label"]): 0.0 for tier in RISK_TIERS}
            for label, population in tier_populations.items():
                canonical_tiers[canonical_risk_label(str(label))] += float(population or 0)
            summary["tier_populations_millions"] = canonical_tiers

    return normalized


def country_rows(season: WebDataSeason = "Annual") -> list[dict[str, Any]]:
    scores = country_npwei_by_season()[season]
    rows = []
    for country, value in country_pwe().items():
        npwei = scores[country]
        risk = get_risk_tier(npwei)
        rows.append(
            {
                "country": country,
                "id": country_name_to_id(country),
                "npwei": npwei,
                "pwe": float(value[season]),
                "rank": 0,
                "riskColor": risk["color"],
                "riskLabel": risk["label"],
                "riskTone": risk["tone"],
                "urbanPopulationMillions": float(value["urban_population_millions"] or 0),
            }
        )
    return _rank(sorted(rows, key=lambda row: (-row["npwei"], -row["urbanPopulationMillions"])))


def city_rows(season: WebDataSeason = "Annual") -> list[dict[str, Any]]:
    annual_scores = city_npwei_by_season()["Annual"]
    djf_scores = city_npwei_by_season()["DJF"]
    jja_scores = city_npwei_by_season()["JJA"]
    selected_scores = city_npwei_by_season()[season]
    rows = []

    for city, value in cities_pwe().items():
        npwei = selected_scores[city]
        risk = get_risk_tier(npwei)
        rows.append(
            {
                "annualNpwei": annual_scores[city],
                "country": value["country"],
                "countryId": country_name_to_id(str(value["country"])),
                "djfNpwei": djf_scores[city],
                "jjaNpwei": jja_scores[city],
                "lat": float(value["lat"]),
                "lon": float(value["lon"]),
                "name": city,
                "id": slug_id(city),
                "npwei": npwei,
                "pwe": float(value[f"{season}_pwe"]),
                "rank": 0,
                "riskColor": risk["color"],
                "riskLabel": risk["label"],
                "riskTone": risk["tone"],
                "seasonGap": djf_scores[city] - jja_scores[city],
                "urbanPop": float(value["urban_pop"]),
            }
        )

    return _rank(sorted(rows, key=lambda row: (-row["npwei"], -row["urbanPop"])))


def health_risk_tier_rows(season: WebDataSeason = "Annual") -> list[dict[str, Any]]:
    city_totals = {tier["label"]: 0.0 for tier in RISK_TIERS}
    for row in city_rows(season):
        city_totals[str(row["riskLabel"])] += float(row["urbanPop"])
    total = sum(city_totals.values())

    rows = []
    for tier in RISK_TIERS:
        population = city_totals[str(tier["label"])]
        rows.append(
            {
                "color": tier["color"],
                "label": tier["label"],
                "populationMillions": population,
                "share": (population / total) * 100 if total else 0,
                "tone": tier["tone"],
            }
        )
    return rows


def seasonal_trend_rows() -> list[dict[str, int | str | None]]:
    values = [
        float(year_values[season])
        for year_values in seasonal_trend().values()
        for season in WEB_DATA_SEASONS
        if is_finite_number(year_values.get(season))
    ]
    if not values:
        return []
    minimum = min(values)
    maximum = max(values)
    span = maximum - minimum

    rows: list[dict[str, int | str | None]] = []
    for year, year_values in sorted(seasonal_trend().items(), key=lambda item: int(item[0])):
        row: dict[str, int | str | None] = {"year": year}
        for season in WEB_DATA_SEASONS:
            value = year_values.get(season)
            row[season] = round(((float(value) - minimum) / span) * 100) if is_finite_number(value) and span else 0 if is_finite_number(value) else None
        rows.append(
            row
        )
    return rows


def adapted_dataset() -> dict[str, Any]:
    adapted_cities = deepcopy(cities_pwe())
    for season, scores in city_npwei_by_season().items():
        for city, score in scores.items():
            adapted_cities[city][f"{season}_npwei"] = score

    return {
        "citiesPwe": adapted_cities,
        "countryPwe": country_pwe(),
        "healthImpact": health_impact(),
        "seasonalTrend": seasonal_trend(),
        "summary": summary(),
        "cityRows": {season: city_rows(season) for season in WEB_DATA_SEASONS},
        "countryRows": {season: country_rows(season) for season in WEB_DATA_SEASONS},
        "healthRiskTierRows": {season: health_risk_tier_rows(season) for season in WEB_DATA_SEASONS},
        "seasonalTrendRows": seasonal_trend_rows(),
        "riskTiers": RISK_TIERS,
        "seasons": WEB_DATA_SEASONS,
    }


def annual_metrics(country_id: str = "all", year: int | None = None) -> list[dict[str, Any]]:
    selected_years = [year] if year else years()
    selected = selected_country_names(country_id)
    rows = []

    for country in selected:
        values = country_pwe()[country]
        for item_year in selected_years:
            year_multiplier = year_trend_multiplier(item_year)
            annual = float(values["Annual"]) * year_multiplier
            dry = float(values["DJF"]) * year_multiplier
            wet = float(values["JJA"]) * year_multiplier
            npwei = country_npwei_by_season()["Annual"][country]
            rows.append(
                {
                    "countryId": country_name_to_id(country),
                    "year": item_year,
                    "no2": round(pwe_to_column(annual), 2),
                    "dryNo2": round(pwe_to_column(dry), 2),
                    "wetNo2": round(pwe_to_column(wet), 2),
                    "populationExposure": round(pwe_to_exposure(annual), 1),
                    "fireCount": fire_count_proxy(npwei, item_year, "Annual"),
                    "pwe": annual,
                    "npwei": npwei,
                }
            )
    return rows


def monthly_metrics(country_id: str = "all", year: int = 2024, month: int | None = None, season: ApiSeason = "all") -> list[dict[str, Any]]:
    rows = []
    selected = selected_country_names(country_id)

    for country in selected:
        values = country_pwe()[country]
        for item_month in range(1, 13):
            item_season = season_for_month(item_month)
            if month and item_month != month:
                continue
            if season != "all" and item_season != season:
                continue

            seasonal_key: WebDataSeason = "DJF" if item_season == "dry" else "JJA"
            base = float(values[seasonal_key]) * year_trend_multiplier(year)
            annual = float(values["Annual"]) * year_trend_multiplier(year)
            cycle = math.cos((item_month - 1) / 12 * math.pi * 2) * 0.035
            pwe = base * (1 + cycle)
            npwei = country_npwei_by_season()[seasonal_key][country]
            rows.append(
                {
                    "countryId": country_name_to_id(country),
                    "year": year,
                    "month": item_month,
                    "season": item_season,
                    "no2": round(pwe_to_column(pwe), 2),
                    "fireCount": max(1, round(fire_count_proxy(npwei, year, seasonal_key) / 12)),
                    "populationExposure": round(pwe_to_exposure(pwe), 1),
                    "pwe": pwe,
                    "npwei": round((npwei + country_npwei_by_season()["Annual"][country]) / 2),
                    "annualPwe": annual,
                }
            )
    return rows


def hotspots(country_id: str = "all") -> list[dict[str, Any]]:
    country_names = set(selected_country_names(country_id))
    rows = []
    for row in city_rows("Annual"):
        if row["country"] not in country_names:
            continue
        rows.append(
            {
                "id": f"hotspot-{row['id']}",
                "countryId": row["countryId"],
                "cityId": row["id"],
                "label": row["name"],
                "coordinates": (row["lon"], row["lat"]),
                "no2": round(pwe_to_column(float(row["pwe"])), 2),
                "fireIntensity": round(25 + float(row["npwei"]) * 0.9),
                "populationExposure": round(pwe_to_exposure(float(row["pwe"])), 1),
                "npwei": row["npwei"],
                "riskLabel": row["riskLabel"],
            }
        )
    return sorted(rows, key=lambda row: row["no2"], reverse=True)


def hotspot_threshold(rows: Iterable[dict[str, Any]]) -> float:
    values = sorted(float(row["no2"]) for row in rows)
    if not values:
        return 0
    return values[int(len(values) * 0.75)]


def dashboard_summary(country_id: str = "all", year: int = 2024, month: int | None = None, season: ApiSeason = "all") -> dict[str, Any]:
    monthly = monthly_metrics(country_id, year, month, season)
    previous = monthly_metrics(country_id, max(years()[0], year - 1), month, season)
    hotspot_rows = hotspots(country_id)
    threshold = hotspot_threshold(hotspot_rows)
    mean_no2 = round(mean(row["no2"] for row in monthly), 2) if monthly else 0
    previous_no2 = round(mean(row["no2"] for row in previous), 2) if previous else 0

    return {
        "meanNo2": mean_no2,
        "deltaNo2": round(mean_no2 - previous_no2, 2),
        "populationExposure": round(sum(row["populationExposure"] for row in monthly), 1),
        "fireCount": round(sum(row["fireCount"] for row in monthly)),
        "hotspotThreshold": threshold,
        "topQuartileHotspots": len([row for row in hotspot_rows if row["no2"] >= threshold]),
    }


def country_ranking(year: int = 2024, season: ApiSeason = "all") -> list[dict[str, Any]]:
    selected_season = season_to_web_data(season)
    threshold = hotspot_threshold(hotspots())
    rows = []
    for row in country_rows(selected_season):
        country_hotspots = hotspots(str(row["id"]))
        rows.append(
            {
                "id": row["id"],
                "name": row["country"],
                "no2": round(pwe_to_column(float(row["pwe"])), 2),
                "exposure": round(pwe_to_exposure(float(row["pwe"]))),
                "fireCount": fire_count_proxy(float(row["npwei"]), year, selected_season),
                "hotspotShare": round(
                    len([hotspot for hotspot in country_hotspots if hotspot["no2"] >= threshold]) / max(1, len(country_hotspots)) * 100
                ),
                "npwei": row["npwei"],
                "riskLabel": row["riskLabel"],
            }
        )
    return sorted(rows, key=lambda item: item["no2"], reverse=True)


def pwe_to_column(value: float) -> float:
    return value / 1_000_000_000_000_000


def pwe_to_exposure(value: float) -> float:
    return value / 1_000_000_000_000


def year_trend_multiplier(year: int) -> float:
    trend = seasonal_trend()
    if str(year) not in trend or not is_finite_number(trend[str(year)].get("Annual")):
        return 1.0
    reference = float(summary()["wa_pwe_annual"])
    if reference == 0:
        return 1.0
    return float(trend[str(year)]["Annual"]) / reference


def fire_count_proxy(npwei: float, year: int, season: WebDataSeason) -> int:
    season_multiplier = 1.25 if season == "DJF" else 0.85 if season == "JJA" else 1.0
    year_multiplier = 1 + (year - years()[0]) * 0.035
    return round((180 + npwei * 9.5) * season_multiplier * year_multiplier)


def slug_id(value: str) -> str:
    normalized = value.lower().replace("ô", "o").replace("è", "e").replace("é", "e").replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")


def _rank(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**row, "rank": index + 1} for index, row in enumerate(rows)]


def is_finite_number(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False
