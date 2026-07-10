# ETL

The MVP pipeline exports deterministic fixtures for local development. The production dataset cache is generated from raw HAQ TROPOMI NO2, GPW 2020 population, city polygons, and country polygons without changing the dashboard contract.

```bash
cd backend
python -m etl.pipeline --country-id all --year 2025
```

The raw cache generator lives in `scripts/generate_dataset.py`. It recomputes country PWE, city PWE, health summaries, seasonal trends, and NO2 vector tiles from raw inputs. Prepare city polygons from Copernicus GHSL Urban Centres boundaries first:

```bash
python scripts/prepare_city_polygons.py --urban-centres-shp ./raw/GHSL_urban_centres_2020.shp --urban-centres-attributes ./raw/GHS_UCDB_GLOBE_R2024A.gpkg --country-polygons ../exposure-frontend/src/data/westAfricaBoundary.json --out ./raw/west_africa_city_polygons.geojson
python scripts/generate_dataset.py --no2-dir ./raw/no2 --population-tif ./raw/gpw-v4-population-count_2020.tif --city-polygons ./raw/west_africa_city_polygons.geojson --country-polygons ../exposure-frontend/src/data/westAfricaBoundary.json --years 2020 2021 2022 2023 2024 2025
```
