# THIWASCO Smart Water Surveillance Backend

Prototype backend for an IoT-based smart water surveillance system for Thika Water and Sanitation Company.

The backend uses pure Python for HTTP handling, SQLAlchemy ORM for PostgreSQL persistence, Alembic for migrations, and `uv` for package management. There is no external web framework or Docker dependency.

## Setup

```bash
uv sync
cp .env.example .env
```

Edit `.env` with your PostgreSQL connection string and secrets. For Neon, use the SQLAlchemy psycopg driver prefix:

```env
DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST/DATABASE?sslmode=require&channel_binding=require"
JWT_SECRET="replace-with-a-long-random-secret"
SENSOR_API_KEY="replace-with-a-sensor-ingestion-key"
```

Apply the database migrations:

```bash
uv run python -m alembic upgrade head
```

## Start The Project

Start the plain-Python HTTP server:

```bash
uv run python -m app.main
```

The server listens on `http://127.0.0.1:8000` by default.

- API health/root: `http://127.0.0.1:8000/`
- Login page: `http://127.0.0.1:8000/login`
- Web dashboard: `http://127.0.0.1:8000/dashboard`

Start at `/login` and sign in with an existing administrator or operator account. After authentication, the app opens `/dashboard`. The dashboard integrates the existing API endpoints for sensors, readings, alerts, reports, thresholds, users, and service health.

Seed or update an admin from a Python shell after migrations:

```bash
uv run python -c "from sqlalchemy import select; from app.db import SessionLocal; from app.models import User, UserRole; from app.security import hash_password; db=SessionLocal(); email='comsiwende@gmail.com'; user=db.scalar(select(User).where(User.email==email)); user = user or User(email=email); user.full_name='Comfortine Siwende'; user.password_hash=hash_password('admin123'); user.role=UserRole.admin; user.is_active=True; db.add(user); db.commit(); print(user.id); db.close()"
```

## Sensor Ingestion

Sensors post readings using `X-Sensor-Api-Key`.

```bash
curl -X POST http://127.0.0.1:8000/sensors/data \
  -H 'Content-Type: application/json' \
  -H 'X-Sensor-Api-Key: change-this-sensor-key' \
  -d '{
    "sensor_code": "THIKA-RIVER-01",
    "sensor_name": "Thika River Intake",
    "location": "Thika River intake",
    "readings": [
      {"parameter": "ph", "value": 7.2, "unit": "pH"},
      {"parameter": "turbidity", "value": 4.1, "unit": "NTU"}
    ]
  }'
```

## HTTP Endpoints

- `POST /auth/login`
- `POST /auth/logout`
- `POST /auth/refresh`
- `GET /auth/me`
- `POST /sensors/data`
- `GET /sensors`
- `GET /sensors/{id}`
- `GET /sensors/{id}/readings`
- `PUT /sensors/{id}/status`
- `GET /monitoring/current`
- `GET /monitoring/parameters`
- `GET /monitoring/alerts/active`
- `GET /monitoring/history`
- `GET /alerts`
- `GET /alerts/{id}`
- `POST /alerts/{id}/acknowledge`
- `POST /alerts/{id}/resolve`
- `GET /alerts/stats`
- `GET /reports`
- `POST /reports/generate`
- `GET /reports/{id}/download`
- `DELETE /reports/{id}`
- `GET /admin/thresholds`
- `PUT /admin/thresholds`
- `GET /admin/users`
- `POST /admin/users`
- `DELETE /admin/users/{id}`
- `GET /admin/health`

## Architecture

- `app/core`: configuration
- `app/models`: SQLAlchemy ORM models
- `app/services`: business logic
- `app/tools`: reusable validation, threshold, notification, and report helpers
- `app/nodes`: sensor-processing pipeline
- `app/agents`: recommendation logic for water-quality events
- `app/http.py`: standard-library HTTP API
