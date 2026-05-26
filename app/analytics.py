from __future__ import annotations

from dataclasses import dataclass
from statistics import mean
from typing import Iterable, Literal

Season = Literal["all", "dry", "wet"]

YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]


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


COUNTRIES = [
    Country("gha", "GHA", "Ghana", "Gulf of Guinea", 34_120_000, (-1.02, 7.95), 18.4),
    Country("nga", "NGA", "Nigeria", "Gulf of Guinea", 229_200_000, (8.67, 9.08), 24.7),
    Country("sen", "SEN", "Senegal", "Sahel Atlantic", 18_130_000, (-14.45, 14.5), 14.8),
    Country("civ", "CIV", "Cote d'Ivoire", "Mano-Gulf", 31_200_000, (-5.55, 7.54), 16.6),
    Country("ben", "BEN", "Benin", "Gulf of Guinea", 14_110_000, (2.3, 9.33), 15.7),
    Country("tgo", "TGO", "Togo", "Gulf of Guinea", 9_300_000, (0.82, 8.62), 13.9),
    Country("bfa", "BFA", "Burkina Faso", "Sahel", 23_830_000, (-1.56, 12.24), 12.8),
    Country("mli", "MLI", "Mali", "Sahel", 24_480_000, (-3.99, 17.57), 11.9),
    Country("ner", "NER", "Niger", "Sahel", 27_300_000, (8.08, 17.61), 12.3),
    Country("gin", "GIN", "Guinea", "Mano River", 14_750_000, (-10.94, 10.44), 10.7),
    Country("lbr", "LBR", "Liberia", "Mano River", 5_600_000, (-9.43, 6.43), 9.6),
    Country("sle", "SLE", "Sierra Leone", "Mano River", 8_900_000, (-11.78, 8.46), 10.1),
]

CITIES = [
    City("accra", "Accra", "gha", 2_560_000, (-0.19, 5.56)),
    City("kumasi", "Kumasi", "gha", 3_490_000, (-1.62, 6.69)),
    City("lagos", "Lagos", "nga", 16_600_000, (3.38, 6.52)),
    City("abuja", "Abuja", "nga", 3_770_000, (7.49, 9.07)),
    City("kano", "Kano", "nga", 4_670_000, (8.52, 12.0)),
    City("dakar", "Dakar", "sen", 3_930_000, (-17.45, 14.69)),
    City("abidjan", "Abidjan", "civ", 5_680_000, (-4.02, 5.36)),
    City("cotonou", "Cotonou", "ben", 780_000, (2.43, 6.37)),
    City("lome", "Lome", "tgo", 2_100_000, (1.22, 6.13)),
    City("ouaga", "Ouagadougou", "bfa", 2_920_000, (-1.52, 12.37)),
    City("bamako", "Bamako", "mli", 2_920_000, (-8.0, 12.64)),
    City("niamey", "Niamey", "ner", 1_390_000, (2.11, 13.51)),
    City("conakry", "Conakry", "gin", 2_050_000, (-13.68, 9.64)),
    City("monrovia", "Monrovia", "lbr", 1_670_000, (-10.8, 6.31)),
    City("freetown", "Freetown", "sle", 1_210_000, (-13.23, 8.48)),
]


def population_weighted_exposure(no2_ppb: float, population: int) -> float:
    return round((no2_ppb * population) / 1_000_000, 1)


def season_for_month(month: int) -> Literal["dry", "wet"]:
    return "dry" if month <= 4 or month >= 11 else "wet"


def annual_no2(country: Country, year: int) -> float:
    index = COUNTRIES.index(country)
    year_index = YEARS.index(year)
    recovery = -1.9 if year == 2020 else year_index * 0.55
    industrial = 1.8 if country.id == "nga" else 0.9 if country.id in {"gha", "civ"} else 0
    sahel = 0.7 if country.region == "Sahel" else 0
    wave = __import__("math").sin((index + 1) * 0.9 + year_index * 0.7) * 0.85
    return round(country.baseline_no2 + recovery + industrial + sahel + wave, 1)


def annual_metrics(country_id: str = "all", year: int | None = None) -> list[dict]:
    countries = _countries(country_id)
    years = [year] if year else YEARS
    rows = []
    for country in countries:
        for item_year in years:
            no2 = annual_no2(country, item_year)
            dry = round(no2 + (3.4 if country.region == "Sahel" else 2.2), 1)
            wet = round(no2 - (1.8 if country.region == "Sahel" else 1.2), 1)
            fire_count = round((920 if country.region == "Sahel" else 410) + no2 * 17 + (item_year - 2019) * 38)
            rows.append(
                {
                    "countryId": country.id,
                    "year": item_year,
                    "no2": no2,
                    "dryNo2": dry,
                    "wetNo2": wet,
                    "populationExposure": population_weighted_exposure(no2, country.population),
                    "fireCount": fire_count,
                }
            )
    return rows


def monthly_metrics(country_id: str = "all", year: int = 2025, month: int | None = None, season: Season = "all") -> list[dict]:
    rows = []
    for annual in annual_metrics(country_id, year):
        country = next(item for item in COUNTRIES if item.id == annual["countryId"])
        for item_month in range(1, 13):
            item_season = season_for_month(item_month)
            if month and item_month != month:
                continue
            if season != "all" and item_season != season:
                continue
            cycle = __import__("math").cos((item_month - 1) / 12 * __import__("math").pi * 2) * 1.2
            dry_boost = 2.4 if item_season == "dry" else -1.0
            harmattan = 1.3 if country.region == "Sahel" and item_season == "dry" else 0
            no2 = round(annual["no2"] + dry_boost + harmattan + cycle, 1)
            fire_count = max(35, round(annual["fireCount"] / 12 + (130 if item_season == "dry" else -55) + cycle * 24))
            rows.append(
                {
                    "countryId": country.id,
                    "year": year,
                    "month": item_month,
                    "season": item_season,
                    "no2": no2,
                    "fireCount": fire_count,
                    "populationExposure": population_weighted_exposure(no2, country.population),
                }
            )
    return rows


def hotspots(country_id: str = "all") -> list[dict]:
    rows = []
    for index, city in enumerate(CITIES):
        if country_id != "all" and city.country_id != country_id:
            continue
        country = next(item for item in COUNTRIES if item.id == city.country_id)
        no2 = round(country.baseline_no2 + __import__("math").log10(city.population) * 2.1 + (index % 3) * 1.4, 1)
        rows.append(
            {
                "id": f"hotspot-{city.id}",
                "countryId": city.country_id,
                "cityId": city.id,
                "label": city.name,
                "coordinates": city.coordinates,
                "no2": no2,
                "fireIntensity": round((76 if country.region == "Sahel" else 42) + (index % 5) * 9),
                "populationExposure": round((no2 * city.population) / 100_000, 1),
            }
        )
    rows.extend(
        [
            {"id": "hotspot-volta-fire", "countryId": "gha", "label": "Volta dry season plume", "coordinates": (0.5, 7.2), "no2": 26.1, "fireIntensity": 91, "populationExposure": 330},
            {"id": "hotspot-kaduna-corridor", "countryId": "nga", "label": "Kaduna transport corridor", "coordinates": (7.44, 10.52), "no2": 34.7, "fireIntensity": 67, "populationExposure": 1180},
            {"id": "hotspot-dakar-industrial", "countryId": "sen", "label": "Dakar industrial zone", "coordinates": (-17.33, 14.75), "no2": 27.6, "fireIntensity": 39, "populationExposure": 610},
        ]
    )
    return sorted([row for row in rows if country_id == "all" or row["countryId"] == country_id], key=lambda row: row["no2"], reverse=True)


def hotspot_threshold(rows: Iterable[dict]) -> float:
    values = sorted(float(row["no2"]) for row in rows)
    if not values:
        return 0
    return values[int(len(values) * 0.75)]


def dashboard_summary(country_id: str = "all", year: int = 2025, month: int | None = None, season: Season = "all") -> dict:
    monthly = monthly_metrics(country_id, year, month, season)
    previous = monthly_metrics(country_id, max(YEARS[0], year - 1), month, season)
    threshold = hotspot_threshold(hotspots(country_id))
    mean_no2 = round(mean(row["no2"] for row in monthly), 1) if monthly else 0
    previous_no2 = round(mean(row["no2"] for row in previous), 1) if previous else 0
    return {
        "meanNo2": mean_no2,
        "deltaNo2": round(mean_no2 - previous_no2, 1),
        "populationExposure": round(sum(row["populationExposure"] for row in monthly), 1),
        "fireCount": round(sum(row["fireCount"] for row in monthly)),
        "hotspotThreshold": threshold,
        "topQuartileHotspots": len([row for row in hotspots(country_id) if row["no2"] >= threshold]),
    }


def country_ranking(year: int = 2025, season: Season = "all") -> list[dict]:
    rows = []
    threshold = hotspot_threshold(hotspots())
    for country in COUNTRIES:
        monthly = monthly_metrics(country.id, year, None, season)
        country_hotspots = hotspots(country.id)
        rows.append(
            {
                "id": country.id,
                "name": country.name,
                "no2": round(mean(row["no2"] for row in monthly), 1),
                "exposure": round(sum(row["populationExposure"] for row in monthly)),
                "fireCount": round(sum(row["fireCount"] for row in monthly)),
                "hotspotShare": round(len([row for row in country_hotspots if row["no2"] >= threshold]) / len(country_hotspots) * 100),
            }
        )
    return sorted(rows, key=lambda row: row["no2"], reverse=True)


def _countries(country_id: str) -> list[Country]:
    return COUNTRIES if country_id == "all" else [country for country in COUNTRIES if country.id == country_id]
