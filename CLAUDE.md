# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Canvas LMS API Simulator — a FastAPI service that replays historical student clickstream data (page views, enrollments, grades) through Canvas-compatible REST endpoints. Built for TM3 backend development without requiring a live Canvas instance. Uses DuckDB to query parquet/CSV files and a TimeMachine to shift 2023-semester timestamps to the present.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run server
uvicorn src.main:app --port 8080

# Run all tests
pytest -v

# Run a single test file
pytest tests/test_routes.py -v

# Run a single test
pytest tests/test_routes.py::test_page_views_returns_data -v

# Lint
ruff check src/ tests/

# Prepare data (requires external Plataforma-Educativa repo)
python scripts/prepare_data.py --source ../Plataforma-Educativa/DATA --output ./data
```

## Architecture

**Stack:** Python 3.11, FastAPI, DuckDB, uvicorn. Config via Pydantic Settings + env vars. Deployed on Fly.io with Docker.

### Core components (all in `src/`)

- **`main.py`** — App init, lifespan (creates DB/TimeMachine/Stats on startup), middleware for request stats tracking
- **`time_machine.py`** — Central to the system. Maps historical dates (2023 semester) ↔ simulation time. Starts **paused**; data only becomes visible after `start()`. All query filtering and response timestamps go through this
- **`db.py`** — DuckDB in-memory engine. Creates views over `data/page_views/*.parquet` (per-student files named `all_page_views_{user_id}.parquet`) and `data/grades.csv`. All queries are parameterized
- **`transforms.py`** — Converts raw parquet/CSV rows to Canvas JSON format. Handles Chilean grade scale (1.0–7.0) → Canvas percentage (0–100). Shifts timestamps via TimeMachine
- **`pagination.py`** — Two styles: bookmark-based (base64 JSON cursor with `created_at` + `id`) for page_views, page-number-based with Link headers for enrollments/courses
- **`auth.py`** — Bearer token auth for `/api/v1/*` routes; optional query-param token for `/dashboard/*`
- **`stats.py`** / **`sync_tracker.py`** — In-memory request metrics and activity snapshot deltas

### Routes (`src/routes/`)

All `/api/v1/*` routes require Bearer token auth and return Canvas-compatible JSON with rate-limit headers.

- `page_views.py` — Bookmark-paginated clickstream (newest-first keyset pagination)
- `enrollments.py` — Page-number-paginated course enrollments with optional grades
- `courses.py` — Course discovery from grades data
- `analytics.py` — Aggregated student activity summaries per course
- `dashboard.py` — Debug UI controls (start/pause/reset/set-time/snapshot)

### Dashboard (`dashboard/`)

Alpine.js + Tailwind CSS single-page app. Polls `/dashboard/stats` for real-time updates. Served as static files.

### Time flow

Client request (simulation time) → TimeMachine converts to historical time → DuckDB queries parquet → results shifted back to simulation time → Canvas JSON response.

## Data

Runtime data lives in `data/` (gitignored). Per-student parquet files in `data/page_views/`, enrollment/grade CSV at `data/grades.csv`. Test fixtures generate temporary data in `conftest.py` — no external data needed for tests.

## Testing

pytest with async support (`asyncio_mode = "auto"`). Tests use `httpx.AsyncClient` with ASGI transport. The test `conftest.py` creates a temporary data directory with minimal parquet/CSV fixtures and configures TimeMachine so all 2023 test data is visible.

## Configuration

Ruff: line-length 100, target Python 3.11. All state stored on `app.state` (TimeMachine, Database, RequestStats, SyncTracker) — no persistent storage beyond the data files. Errors returned in Canvas format: `{"errors": [{"message": "..."}]}`.
