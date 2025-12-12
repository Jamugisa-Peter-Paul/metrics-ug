# Metrics.ug Backend (FastAPI + Neon)

- FastAPI (async)
- SQLAlchemy 2.0 + asyncpg
- Alembic (async)
- Neon Postgres via SSL

## Setup

1) Copy and edit environment:
- Use the provided Neon URL
- Keep CORS and hosts as JSON arrays

2) Install:
```bash
pip install -r requirements.txt
```

3) Initialize DB (optional, app also auto-creates):
```bash
alembic upgrade head
```

4) Run:
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Health endpoint:
- `GET /health`
- `GET /api/v1/health/` (router)