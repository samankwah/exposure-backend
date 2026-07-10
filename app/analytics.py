from __future__ import annotations

from .dataset import (
    cities,
    countries,
    country_ranking,
    dashboard_summary,
    hotspots,
    monthly_metrics,
    annual_metrics,
    hotspot_threshold,
    years,
)

COUNTRIES = countries()
CITIES = cities()
YEARS = years()


def population_weighted_exposure(no2_ppb: float, population: int) -> float:
    return round((no2_ppb * population) / 1_000_000, 1)
