# Canvas LMS API Simulator

Standalone simulator that serves parquet page-view data through Canvas-compatible REST endpoints with real-time replay. Built for TM3 backend development without a live Canvas instance.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Prepare data (from Plataforma-Educativa/DATA/)
python scripts/prepare_data.py --source ../Plataforma-Educativa/DATA --output ./data

# Validate data
python scripts/validate_data.py --data ./data

# Run server
uvicorn src.main:app --port 8080
```

## Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health` | No | Health check + simulation status |
| GET | `/api/v1/users/self` | Bearer | Admin user profile |
| GET | `/api/v1/users/{id}/page_views` | Bearer | Paginated clickstream data |
| GET | `/api/v1/courses/{id}/enrollments` | Bearer | Students + grades per course |
| GET | `/api/v1/accounts/{id}/courses` | Bearer | Course discovery |
| GET | `/api/v1/courses/{id}/analytics/student_summaries` | Bearer | Activity aggregates |
| GET | `/dashboard` | Optional | Debug dashboard UI |
| GET | `/dashboard/stats` | Optional | Real-time KPIs (JSON) |
| POST | `/dashboard/reset` | Optional | Reset simulation to t=0 |
| POST | `/dashboard/set-time` | Optional | Jump to specific time |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `CANVAS_API_TOKEN` | `dev-token` | Bearer token for API auth |
| `DATA_DIR` | `./data` | Path to filtered parquet + grades |
| `SIMULATION_START` | `2026-03-01T00:00:00Z` | When simulation begins |
| `HISTORICAL_START` | `2023-03-01T00:00:00Z` | Semester start in parquet data |
| `HISTORICAL_END` | `2023-07-31T23:59:59Z` | Semester end in parquet data |
| `DASHBOARD_TOKEN` | _(empty)_ | Optional dashboard auth token |

## Time Machine

The simulator shifts historical dates to present time. Data "appears" naturally as time advances from `SIMULATION_START`:

```
Client requests start_time=2026-03-15
  → to_historical(): subtract offset → 2023-03-15
  → DuckDB query filtered by historical_now()
  → to_simulation(): add offset → response dates in 2026
```

Use the dashboard to reset or jump to specific points in the semester.

## TM3 Backend Connection

```env
CANVAS_ADAPTER=api
CANVAS_BASE_URL=https://canvas-simulator.fly.dev
CANVAS_API_TOKEN=<same token>
```

## Deploy to Fly.io

```bash
fly apps create canvas-simulator
fly volumes create canvas_data --region scl --size 3
fly deploy
fly ssh sftp shell  # upload data/page_views/ and data/grades.csv to /data/
fly secrets set CANVAS_API_TOKEN=<token>
```

## Tests

```bash
pip install -r requirements.txt pytest-anyio
pytest -v
```
