import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Database
from .stats import RequestStats
from .sync_tracker import SyncTracker
from .time_machine import TimeMachine

# ── Logging setup ──
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-14s  %(message)s",
    datefmt="%H:%M:%S",
)
# Silence noisy uvicorn access logs so our logs stand out
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

log = logging.getLogger("simulator")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    app.state.time_machine = TimeMachine(
        historical_start=settings.historical_start,
        historical_end=settings.historical_end,
        simulation_start=settings.simulation_start,
    )
    app.state.db = Database(settings.data_dir)
    app.state.stats = RequestStats()
    app.state.sync_tracker = SyncTracker()

    students = app.state.db.count_students()
    courses = app.state.db.count_courses()
    total_pv = app.state.db.count_total_page_views()
    log.info("=" * 55)
    log.info("Canvas Simulator ready")
    log.info("  Students: %d  |  Courses: %d  |  Page views: %s", students, courses, f"{total_pv:,}")
    log.info("  Historical: %s -> %s", settings.historical_start, settings.historical_end)
    log.info("  Sim start:  %s", settings.simulation_start)
    log.info("  Status:     PAUSED (click Start on dashboard)")
    log.info("=" * 55)

    yield

    # Shutdown
    log.info("Shutting down — closing DuckDB")
    app.state.db.close()


app = FastAPI(
    title="Canvas LMS API Simulator",
    description="Serves parquet data through Canvas-compatible REST endpoints",
    version="1.0.0",
    lifespan=lifespan,
)


# Middleware: track response time + log API calls
@app.middleware("http")
async def track_response_time(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    elapsed_ms = (time.time() - start) * 1000
    path = request.url.path

    if hasattr(request.app.state, "stats") and path.startswith("/api/"):
        request.app.state.stats._response_times.append(elapsed_ms)

    if response.status_code >= 400 and hasattr(request.app.state, "stats"):
        request.app.state.stats.record_error()
        if not path.startswith("/dashboard/"):
            log.warning("  %s %s -> %d (%.0fms)", request.method, path, response.status_code, elapsed_ms)

    return response


# Register route modules
from .routes import analytics, courses, dashboard, enrollments, health, page_views, users

app.include_router(health.router)
app.include_router(users.router)
app.include_router(page_views.router)
app.include_router(enrollments.router)
app.include_router(courses.router)
app.include_router(analytics.router)
app.include_router(dashboard.router)


# Serve dashboard HTML and static assets
dashboard_dir = Path(__file__).parent.parent / "dashboard"

app.mount("/dashboard/static", StaticFiles(directory=str(dashboard_dir)), name="dashboard-static")


@app.get("/")
def root_redirect():
    """Redirect root to dashboard."""
    return RedirectResponse(url="/dashboard")


@app.get("/dashboard")
def serve_dashboard():
    """Serve the debug dashboard UI."""
    html_path = dashboard_dir / "index.html"
    if html_path.exists():
        return FileResponse(html_path, media_type="text/html")
    return JSONResponse(
        status_code=404,
        content={"error": "Dashboard not found. Place index.html in dashboard/"},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port)
