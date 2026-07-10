# Deployment

## Local

```bash
cd frontend
cmd /c npm install
cmd /c npm run dev
```

The frontend runs on `http://localhost:3000`. The backend can run separately:

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Docker

```bash
docker compose -f backend/infrastructure/docker-compose.yml up --build
```

## Current Hosted Production

The current public frontend is `https://no2exposure.netlify.app` and the public backend is `https://exposure-backend-eta.vercel.app`.

Backend deployments must set:

```bash
FRONTEND_ALLOWED_ORIGINS=https://no2exposure.netlify.app,http://localhost:3000,http://127.0.0.1:3000
```

The backend image or serverless artifact must include the primary NO2 vector tile cache under `app/dataset_cache/map_tiles/no2`. At minimum, publish:

```text
app/dataset_cache/map_tiles/no2/metadata.json
app/dataset_cache/map_tiles/no2/Annual/
app/dataset_cache/map_tiles/no2/DJF/
app/dataset_cache/map_tiles/no2/JJA/
```

Build the primary cache from raw inputs with:

```bash
python scripts/generate_dataset.py \
  --no2-dir /path/to/haq-monthly-nc4 \
  --population-tif /path/to/gpw-v4-population-count_2020.tif \
  --city-polygons /tmp/west_africa_city_polygons.geojson \
  --country-polygons ../exposure-frontend/src/data/westAfricaBoundary.json \
  --years 2020 2021 2022 2023 2024 2025
```

The production rebuild path first writes the GeoJSON grid cache under `app/dataset_cache/map_grid/no2`, then derives MVT tiles from that same grid. Publish the grid cache with the tile cache so metadata, fallback GeoJSON, and MVT geometry stay aligned.

After deployment, verify:

```bash
curl -i -H "Origin: https://no2exposure.netlify.app" https://exposure-backend-eta.vercel.app/api/dataset/adapted
curl -i https://exposure-backend-eta.vercel.app/api/map/no2/metadata
curl -i https://exposure-backend-eta.vercel.app/api/map/no2/tiles/DJF/2025/4/7/7.mvt
```

## AWS Target

The production target is AWS ECS/Fargate with separate frontend and backend images in ECR. The Terraform scaffold creates the ECS cluster, log group, and image repositories; networking, ALB, secrets, RDS, and task definitions should be finalized when the cloud account and domain are known.
