# ETL

The MVP pipeline exports deterministic fixtures for local development. Production adapters are intentionally separated so live Sentinel-5P, NASA FIRMS, and WorldPop credentials can be added without changing the dashboard contract.

```bash
cd backend
python -m etl.pipeline --country-id all --year 2025
```
