# ETL

The MVP pipeline exports deterministic fixtures for local development. The production dataset cache is generated from raw HAQ TROPOMI NO2, GPW 2020 population, city polygons, and country polygons without changing the dashboard contract.

```bash
cd backend
python -m etl.pipeline --country-id all --year 2025
```

The raw cache generator lives in `scripts/generate_dataset.py`. It recomputes country PWE, city PWE, health summaries, seasonal trends, and NO2 vector tiles from raw inputs:

```bash
python scripts/generate_dataset.py --no2-dir ./raw/no2 --population-tif ./raw/gpw-v4-population-count_2020.tif --city-polygons ./raw/city-polygons.geojson --country-polygons ./raw/country-polygons.geojson
```
