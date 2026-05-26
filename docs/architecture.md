# Architecture

The first release is an interactive web app backed by deterministic sample data.

## Runtime

- Next.js frontend renders the dashboard, map explorer, charts, reports, and admin views.
- FastAPI exposes typed API routes for dashboard panels, NO2 metrics, fire metrics, population exposure, report generation, and placeholder tile URLs.
- PostgreSQL/PostGIS stores countries, cities, monthly NO2, fire detections, and hotspots in production.
- Celery handles long-running fixture refresh, report generation, and future live-data ingestion.

## Data Flow

1. ETL adapters normalize Sentinel-5P NO2, FIRMS fire detections, and WorldPop population grids.
2. Analytics compute monthly NO2, dry/wet season slices, top-quartile hotspots, and population-weighted exposure.
3. API endpoints return typed JSON to the dashboard.
4. The frontend can run from embedded deterministic fixtures when the API is not running.

## Browser MVP

The MVP uses embedded frontend fixtures to make the dashboard runnable immediately. This keeps the user-facing demo independent from live satellite credentials and local Docker availability.
