from __future__ import annotations

import os

from celery import Celery

from app.analytics import dashboard_summary

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery("exposure_worker", broker=REDIS_URL, backend=REDIS_URL)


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
