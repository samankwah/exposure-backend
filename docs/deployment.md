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

## AWS Target

The production target is AWS ECS/Fargate with separate frontend and backend images in ECR. The Terraform scaffold creates the ECS cluster, log group, and image repositories; networking, ALB, secrets, RDS, and task definitions should be finalized when the cloud account and domain are known.
