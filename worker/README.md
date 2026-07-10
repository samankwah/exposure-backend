# Worker

Celery tasks support background refresh and report generation once Redis is available.

```bash
cd backend
celery -A worker.worker.celery_app worker --loglevel=INFO
```

Run scheduled raw dataset refreshes with Celery beat after setting the raw input paths:

```bash
EXPOSURE_NO2_DIR=/data/no2 \
EXPOSURE_POPULATION_TIF=/data/gpw-v4-population-count_2020.tif \
EXPOSURE_CITY_POLYGONS=/data/city-polygons.geojson \
EXPOSURE_COUNTRY_POLYGONS=/data/country-polygons.geojson \
EXPOSURE_YEARS=2020,2021,2022,2023,2024,2025 \
EXPOSURE_DATASET_REFRESH_SCHEDULE_SECONDS=86400 \
celery -A worker.worker.celery_app beat --loglevel=INFO
```
