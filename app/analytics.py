from __future__ import annotations

from .dataset import (
    YEARS,
    cities,
    countries,
    country_ranking,
    dashboard_summary,
    hotspots,
    monthly_metrics,
    annual_metrics,
    hotspot_threshold,
)

COUNTRIES = countries()
CITIES = cities()


def population_weighted_exposure(no2_ppb: float, population: int) -> float:
    return round((no2_ppb * population) / 1_000_000, 1)
