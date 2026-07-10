from __future__ import annotations

import os
from pathlib import Path

from celery import Celery

from app.analytics import dashboard_summary
from scripts.generate_dataset import DEFAULT_FRONTEND_WEB_DATA_DIR, DEFAULT_OUT_DIR, generate_dataset

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery("exposure_worker", broker=REDIS_URL, backend=REDIS_URL)

refresh_schedule_seconds = os.getenv("EXPOSURE_DATASET_REFRESH_SCHEDULE_SECONDS")
if refresh_schedule_seconds:
    celery_app.conf.beat_schedule = {
        "refresh-exposure-dataset": {
            "task": "exposure.refresh_exposure_dataset",
            "schedule": int(refresh_schedule_seconds),
        }
    }


@celery_app.task(name="exposure.refresh_summary")
def refresh_summary(country_id: str = "all", year: int = 2025) -> dict:
    return dashboard_summary(country_id, year)


@celery_app.task(name="exposure.generate_report")
def generate_report(country_id: str = "all", year: int = 2025) -> dict:
    summary = dashboard_summary(country_id, year)
    return {
        "countryId": country_id,
        "year": year,
        "summary": summary,
    }


@celery_app.task(name="exposure.refresh_exposure_dataset")
def refresh_exposure_dataset() -> dict:
    required_env = {
        "EXPOSURE_NO2_DIR": os.getenv("EXPOSURE_NO2_DIR"),
        "EXPOSURE_POPULATION_TIF": os.getenv("EXPOSURE_POPULATION_TIF"),
        "EXPOSURE_CITY_POLYGONS": os.getenv("EXPOSURE_CITY_POLYGONS"),
        "EXPOSURE_COUNTRY_POLYGONS": os.getenv("EXPOSURE_COUNTRY_POLYGONS"),
    }
    missing = [name for name, value in required_env.items() if not value]
    if missing:
        raise RuntimeError(f"Missing dataset refresh environment variable(s): {', '.join(missing)}")

    sync_frontend = os.getenv("EXPOSURE_SYNC_FRONTEND_WEB_DATA", "1") != "0"
    years = parse_years(os.getenv("EXPOSURE_YEARS"))
    return generate_dataset(
        no2_dir=Path(required_env["EXPOSURE_NO2_DIR"] or ""),
        population_tif=Path(required_env["EXPOSURE_POPULATION_TIF"] or ""),
        city_polygons=Path(required_env["EXPOSURE_CITY_POLYGONS"] or ""),
        country_polygons=Path(required_env["EXPOSURE_COUNTRY_POLYGONS"] or ""),
        backend_cache_dir=Path(os.getenv("EXPOSURE_BACKEND_CACHE_DIR", str(DEFAULT_OUT_DIR))),
        frontend_web_data_dir=Path(os.getenv("EXPOSURE_FRONTEND_WEB_DATA_DIR", str(DEFAULT_FRONTEND_WEB_DATA_DIR))) if sync_frontend else None,
        years=years,
        tile_min_zoom=int(os.getenv("EXPOSURE_TILE_MIN_ZOOM", "4")),
        tile_max_zoom=int(os.getenv("EXPOSURE_TILE_MAX_ZOOM", "8")),
        build_map_tiles=os.getenv("EXPOSURE_BUILD_MAP_TILES", "1") != "0",
        clear_grid_map_cache=os.getenv("EXPOSURE_CLEAR_GRID_MAP_CACHE", "1") != "0",
    )


def parse_years(raw_value: str | None) -> list[int] | None:
    if not raw_value or not raw_value.strip():
        return None

    years = []
    for token in raw_value.replace(",", " ").split():
        try:
            years.append(int(token))
        except ValueError as exc:
            raise ValueError(f"EXPOSURE_YEARS contains a non-integer value: {token}") from exc
    return years
