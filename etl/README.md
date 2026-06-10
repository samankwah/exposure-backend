# ETL

The MVP pipeline exports deterministic fixtures for local development. Production adapters are intentionally separated so live Sentinel-5P, NASA FIRMS, and WorldPop credentials can be added without changing the dashboard contract.

```bash
cd backend
python -m etl.pipeline --country-id all --year 2025
```

The raw city PWE cache builder lives in `scripts/build_raw_dataset.py`. It recomputes city PWE from HAQ TROPOMI monthly NetCDF4 files and the GPW 2020 population raster, using city polygons supplied as GeoJSON:

```bash
python scripts/build_raw_dataset.py --no2-dir ./raw/no2 --population-tif ./raw/gpw-v4-population-count_2020.tif --city-polygons ./raw/city-polygons.geojson
```

Country PWE remains sourced from the existing cached `country_pwe.json` in this pass.
