# Online Store - Laboratory Work 10

Production-oriented REST API for the variant 3 online store project.

## Features

- Product, category, purchase and statistics API
- SQLite/SQLAlchemy persistence
- Pydantic environment configuration
- Atomic stock purchases
- Health endpoint
- Multi-stage Docker build
- Non-root container user
- Docker healthcheck and persistent volume
- Docker Compose
- Alembic migration structure
- Coverage and Python 3.11/3.12 CI matrix
- Wheel and source distribution build
- Docker container
- GitHub Actions CI pipeline

## Installation

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -e ".[dev]"
copy .env.example .env
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `Online Store API` | FastAPI title |
| `ENVIRONMENT` | `development` | Runtime environment |
| `DATABASE_URL` | `sqlite+aiosqlite:///./store.db` | Database connection |
| `LOG_LEVEL` | `INFO` | Application logging level |

Do not commit `.env`. Secrets must never be placed in source code, Dockerfile or README.

## Local run

```powershell
python main.py
```

Open `http://localhost:8000/docs` and `http://localhost:8000/health`.

The architecture continues Labs 7–9:
FastAPI -> Service -> Repository -> SQLAlchemy/SQLite, with the
NumPy, cache and profiling implementations retained for the previous
optimization work.

## Tests

```powershell
pytest -v
ruff check .
ruff format --check .
mypy src
pytest --cov=store_api --cov-report=term-missing
alembic upgrade head
```

## Package build

```powershell
python -m pip install build
python -m build
```

Artifacts are written to `dist/`: a wheel (`.whl`) and source distribution (`.tar.gz`).

## Docker

```powershell
docker build -t online-store:1.0 .
docker run --rm -p 8000:8000 -e ENVIRONMENT=production online-store:1.0
```

For persistent SQLite data:

```powershell
docker run --rm -p 8000:8000 `
  -v online-store-data:/app/data `
  -e DATABASE_URL="sqlite+aiosqlite:///./data/store.db" `
  online-store:1.0
```

## API

- `GET /health`
- `GET /categories`
- `GET /categories/{category_id}/products`
- `GET /categories/{category_id}/statistics`
- `GET /products`
- `POST /products`
- `GET /products/{product_id}`
- `PATCH /products/{product_id}`
- `DELETE /products/{product_id}`
- `POST /products/{product_id}/purchase`
- `POST /products/batch`
- `GET /products/statistics`
- `GET /docs`
