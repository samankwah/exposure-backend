# Worker

Celery tasks support background refresh and report generation once Redis is available.

```bash
cd backend
celery -A worker.worker.celery_app worker --loglevel=INFO
```
