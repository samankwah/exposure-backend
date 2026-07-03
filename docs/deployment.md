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

The backend image or serverless artifact must also include a NO2 map cache under `app/dataset_cache/map_grid/no2`. At minimum, publish:

```text
app/dataset_cache/map_grid/no2/metadata.json
app/dataset_cache/map_grid/no2/Annual/2024.json
app/dataset_cache/map_grid/no2/DJF/2024.json
app/dataset_cache/map_grid/no2/JJA/2024.json
```

Build the grid cache from raw inputs with:

```bash
python scripts/build_grid_map_cache.py \
  --no2-dir /path/to/haq-monthly-nc4 \
  --population-tif /path/to/gpw-v4-population-count_2020.tif \
  --years 2024
```

After deployment, verify:

```bash
curl -i -H "Origin: https://no2exposure.netlify.app" https://exposure-backend-eta.vercel.app/api/dataset/adapted
curl -i https://exposure-backend-eta.vercel.app/api/map/no2/grid/metadata
```

## AWS Target

The production target is AWS ECS/Fargate with separate frontend and backend images in ECR. The Terraform scaffold creates the ECS cluster, log group, and image repositories; networking, ALB, secrets, RDS, and task definitions should be finalized when the cloud account and domain are known.
