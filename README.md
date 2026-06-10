# West Africa NO2 Exposure

Interactive MVP for exploring nitrogen dioxide exposure across West Africa with deterministic sample data. The first release is browser-first: a Next.js dashboard with filters, map layers, charts, ranking tables, and exports.

## Repository Layout

- `../frontend` - Next.js 15 interactive dashboard.
- `app` - FastAPI API scaffold with typed sample endpoints.
- `etl` - sample-first ETL pipeline stubs for NO2, fire, and population exposure.
- `worker` - Celery worker scaffold for background processing.
- `infrastructure` - local/prod deployment files for Docker, Nginx, and AWS ECS/Fargate Terraform.
- `docs` - architecture, API, deployment, performance, and scientific assumptions.

## Local Development

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API runs on `http://localhost:8000`. The frontend can run independently from `../frontend`.

## JSON Dataset Cache

Runtime dataset endpoints read local JSON files from `app/dataset_cache`; API requests do not fetch GitHub or any other network source. Refresh the cache explicitly when the upstream `web_data` files change:

```bash
python scripts/refresh_dataset.py
```

By default this copies from `../exposure-frontend/src/data/web_data`. To refresh from a raw GitHub directory, pass a base URL that contains the JSON files:

```bash
python scripts/refresh_dataset.py --source-base-url https://raw.githubusercontent.com/<org>/<repo>/<ref>/web_data
```

Key endpoints include `/api/dataset/country-pwe`, `/api/dataset/cities-pwe`, `/api/dataset/health-impact`, `/api/dataset/summary`, and `/api/dataset/adapted`.

To rebuild city PWE from raw HAQ TROPOMI monthly NetCDF4 files and the GPW 2020 population raster, provide a city polygon GeoJSON at build time:

```bash
python scripts/build_raw_dataset.py \
  --no2-dir /path/to/haq-monthly-nc4 \
  --population-tif /path/to/gpw-v4-population-count_2020.tif \
  --city-polygons /path/to/city-polygons.geojson
```

The raw ETL writes JSON into `app/dataset_cache` by default. Runtime API requests continue to read only those cached JSON files.

## Verification

```bash
python -m unittest discover -s tests
```
