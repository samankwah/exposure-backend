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

## Verification

```bash
python -m unittest discover -s tests
```
