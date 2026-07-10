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

The API allows browser requests from the production Netlify app and local Next.js dev servers by default. Override the comma-separated allowlist when deploying a different frontend origin:

```bash
FRONTEND_ALLOWED_ORIGINS=https://no2exposure.netlify.app,http://localhost:3000,http://127.0.0.1:3000
```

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
The `/api/no2/*` endpoints return aggregate country/city summary values for charts and KPIs; gridded map pixels are served only through the map tile endpoints below.

The authoritative rebuild path starts from raw HAQ TROPOMI monthly NetCDF4 files, the GPW 2020 population raster, city polygons, and country polygons. Country polygons come from `../exposure-frontend/src/data/westAfricaBoundary.json`. Prepare city polygons from Copernicus GHSL Urban Centres boundaries, Epoch 2020, shapefile format, before running the raw ingest:

```bash
python scripts/prepare_city_polygons.py \
  --urban-centres-shp /path/to/GHSL_urban_centres_2020.shp \
  --urban-centres-attributes /path/to/GHS_UCDB_GLOBE_R2024A.gpkg \
  --country-polygons ../exposure-frontend/src/data/westAfricaBoundary.json \
  --out /tmp/west_africa_city_polygons.geojson

python scripts/generate_dataset.py \
  --no2-dir /path/to/haq-monthly-nc4 \
  --population-tif /path/to/gpw-v4-population-count_2020.tif \
  --city-polygons /tmp/west_africa_city_polygons.geojson \
  --country-polygons ../exposure-frontend/src/data/westAfricaBoundary.json \
  --years 2020 2021 2022 2023 2024 2025
```

The command generates `country_pwe.json`, `cities_pwe.json`, `health_impact.json`, `summary.json`, `seasonal_trend.json`, validates the schema, publishes backend cache files, syncs frontend fallback JSON, clears stale map caches, and writes vector tiles into `app/dataset_cache/map_tiles/no2` by default. Runtime API requests continue to read only those cached files.
Map vector tiles are built from the full `app/dataset_cache/map_grid/no2` grid cache so the rendered MVT surface matches the GeoJSON grid fallback. Pass `--legacy-raw-map-tiles` only when you intentionally want the older city/country pixel accumulator tile path.

Celery can run the same path through `exposure.refresh_exposure_dataset`. Configure `EXPOSURE_NO2_DIR`, `EXPOSURE_POPULATION_TIF`, `EXPOSURE_CITY_POLYGONS`, `EXPOSURE_COUNTRY_POLYGONS`, and optionally `EXPOSURE_YEARS` and `EXPOSURE_DATASET_REFRESH_SCHEDULE_SECONDS`.

NO2 map tiles are exposed through:

- `GET /api/map/no2/metadata`
- `GET /api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt`

Tiles contain valid positive PWE pixels inside the West Africa country boundary with `no2_column_molec_cm2`, `population_count`, `pixel_exposure`, `log10_pixel_exposure`, and optional `npwei` comparison values. City and country analytics still use the documented `50 ppl/km²` urban threshold; the map tile surface uses a separate visualization threshold and display quantile metadata so low-density positive exposure cells remain visible.

The frontend falls back to GeoJSON grid cache files when MVT tiles are unavailable:

- `GET /api/map/no2/grid/metadata`
- `GET /api/map/no2/grid/{season}/{year}.json`

Generate the grid fallback cache from raw NO2 and population inputs when you need to inspect or rebuild the canonical grid independently:

```bash
python scripts/build_grid_map_cache.py \
  --no2-dir /path/to/haq-monthly-nc4 \
  --population-tif /path/to/gpw-v4-population-count_2020.tif \
  --years 2024
```

Production deployments should include `app/dataset_cache/map_tiles/no2/metadata.json`, matching MVT files for every exposed season/year, and the canonical `app/dataset_cache/map_grid/no2` files used to derive them.

## Verification

```bash
python -m unittest discover -s tests
```
