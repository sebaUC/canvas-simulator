import logging
import math
import os
import time as _time
from datetime import datetime, timezone

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from ..auth import require_dashboard

log = logging.getLogger("dashboard")

router = APIRouter(prefix="/dashboard", dependencies=[require_dashboard])


@router.get("/stats")
def get_stats(request: Request) -> JSONResponse:
    """Real-time KPIs for the debug dashboard."""
    tm = request.app.state.time_machine
    db = request.app.state.db
    stats = request.app.state.stats

    hist_now = tm.historical_now()

    return JSONResponse(content={
        "simulation": {
            "status": tm.status,
            "simulation_now": tm.simulation_now().isoformat(),
            "historical_now": str(hist_now),
            "elapsed_days": round(tm.elapsed_days(), 1),
            "semester_progress_pct": round(tm.semester_progress_pct(), 1),
            "time_offset_days": round(tm.offset.total_seconds() / 86400),
        },
        "data": {
            "total_students": db.count_students(),
            "total_page_views": db.count_total_page_views(),
            "visible_page_views": db.count_visible_page_views(hist_now),
            "visible_pct": round(
                db.count_visible_page_views(hist_now)
                / max(1, db.count_total_page_views())
                * 100,
                1,
            ),
            "courses": db.count_courses(),
            "latest_visible_event": db.get_latest_visible_event(hist_now),
        },
        "api": stats.to_dict(),
        "memory": _memory_stats(),
    })


@router.post("/start")
def start_simulation(request: Request) -> JSONResponse:
    """Start or resume the simulation."""
    tm = request.app.state.time_machine
    tm.start()
    log.info(">> STARTED  hist_now=%s  progress=%.1f%%", str(tm.historical_now())[:19], tm.semester_progress_pct())
    return JSONResponse(content={
        "status": tm.status,
        "historical_now": str(tm.historical_now()),
        "semester_progress_pct": round(tm.semester_progress_pct(), 1),
    })


@router.post("/pause")
def pause_simulation(request: Request) -> JSONResponse:
    """Pause the simulation."""
    tm = request.app.state.time_machine
    tm.pause()
    log.info("|| PAUSED   hist_now=%s  progress=%.1f%%", str(tm.historical_now())[:19], tm.semester_progress_pct())
    return JSONResponse(content={
        "status": tm.status,
        "historical_now": str(tm.historical_now()),
        "semester_progress_pct": round(tm.semester_progress_pct(), 1),
    })


@router.post("/reset")
def reset_simulation(request: Request) -> JSONResponse:
    """Reset simulation to t=0 and pause."""
    tm = request.app.state.time_machine
    stats = request.app.state.stats
    tracker = request.app.state.sync_tracker

    tm.reset()
    stats.reset()
    tracker.reset()
    log.info("** RESET    back to t=0  hist_now=%s", str(tm.historical_now())[:19])

    return JSONResponse(content={
        "status": tm.status,
        "simulation_start": tm.simulation_start.isoformat(),
        "historical_now": str(tm.historical_now()),
    })


@router.post("/set-time")
async def set_simulation_time(request: Request) -> JSONResponse:
    """Jump simulation to a specific point.

    Body: {"simulation_now": "2026-05-15T00:00:00Z"}
      or: {"historical_now": "2023-05-15T00:00:00Z"}
    """
    body = await request.json()
    tm = request.app.state.time_machine

    if "simulation_now" in body:
        target = datetime.fromisoformat(body["simulation_now"].replace("Z", "+00:00"))
        hist_target = tm.to_historical(target)
        tm.set_historical_now(hist_target)
    elif "historical_now" in body:
        target = datetime.fromisoformat(body["historical_now"].replace("Z", "+00:00"))
        tm.set_historical_now(target)
    else:
        return JSONResponse(
            status_code=400,
            content={"error": "Provide 'simulation_now' or 'historical_now'"},
        )

    log.info("-> JUMP     hist_now=%s  progress=%.1f%%", str(tm.historical_now())[:19], tm.semester_progress_pct())
    return JSONResponse(content={
        "status": "time_set",
        "simulation_now": tm.simulation_now().isoformat(),
        "historical_now": str(tm.historical_now()),
        "semester_progress_pct": round(tm.semester_progress_pct(), 1),
    })


@router.get("/students")
def get_students(
    request: Request,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    sort_by: str = Query("user_id"),
    sort_dir: str = Query("asc"),
) -> JSONResponse:
    """Paginated student list with visible activity counts."""
    tm = request.app.state.time_machine
    db = request.app.state.db

    rows, total = db.get_students_activity(
        before=tm.historical_now(),
        page=page,
        per_page=per_page,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )

    total_pages = max(1, math.ceil(total / per_page))

    return JSONResponse(content={
        "students": rows,
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": total_pages,
        },
    })


@router.post("/snapshot")
def take_snapshot(request: Request) -> JSONResponse:
    """Take a snapshot of current visible activity. Computes deltas vs previous snapshot."""
    tm = request.app.state.time_machine
    db = request.app.state.db
    tracker = request.app.state.sync_tracker

    hist_now = tm.historical_now()
    t0 = _time.time()
    student_activity = db.get_activity_by_student(hist_now)
    snap = tracker.take_snapshot(hist_now, student_activity)
    elapsed = (_time.time() - t0) * 1000

    log.info(
        "SNAPSHOT #%d  hist=%s  +%d views  +%d parts  %d students changed  (%.0fms)",
        snap.id, str(hist_now)[:19], snap.delta_views, snap.delta_participations,
        snap.delta_students, elapsed,
    )

    return JSONResponse(content=snap.to_dict())


@router.get("/snapshots")
def get_snapshots(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
) -> JSONResponse:
    """Get all snapshots, newest first."""
    tracker = request.app.state.sync_tracker
    return JSONResponse(content={
        "snapshots": tracker.get_snapshots(limit),
        "total": len(tracker.snapshots),
    })


def _memory_stats() -> dict:
    """Get process memory usage."""
    try:
        import resource

        rusage = resource.getrusage(resource.RUSAGE_SELF)
        rss_mb = rusage.ru_maxrss / (1024 * 1024)  # macOS reports in bytes
        if os.uname().sysname == "Linux":
            rss_mb = rusage.ru_maxrss / 1024  # Linux reports in KB
        return {"rss_mb": round(rss_mb, 1), "duckdb_mb": None}
    except Exception:
        return {"rss_mb": None, "duckdb_mb": None}
