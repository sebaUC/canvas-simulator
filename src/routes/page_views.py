import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from ..auth import require_auth
from ..pagination import build_bookmark_link_header, decode_bookmark
from ..transforms import page_view_to_canvas

log = logging.getLogger("api.page_views")

router = APIRouter(prefix="/api/v1", dependencies=[require_auth])


@router.get("/users/{user_id}/page_views")
def get_page_views(
    request: Request,
    user_id: int,
    start_time: str | None = Query(None),
    end_time: str | None = Query(None),
    per_page: int = Query(100, ge=1, le=100),
    bookmark: str | None = Query(None),
) -> JSONResponse:
    """Canvas page_views endpoint — bookmark-paginated, newest first."""
    tm = request.app.state.time_machine
    db = request.app.state.db
    stats = request.app.state.stats

    stats.record_request("/api/v1/users/{id}/page_views")

    # Parse time params (these come in simulation time, convert to historical)
    hist_start = None
    hist_end = None
    if start_time:
        sim_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        hist_start = tm.to_historical(sim_dt)
    if end_time:
        sim_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
        hist_end = tm.to_historical(sim_dt)

    # Decode bookmark cursor
    after_created_at = None
    after_id = None
    if bookmark:
        try:
            after_created_at, after_id = decode_bookmark(bookmark)
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={"errors": [{"message": "Invalid bookmark"}]},
            )

    rows = db.get_student_page_views(
        user_id,
        before=tm.historical_now(),
        start_time=hist_start,
        end_time=hist_end,
        limit=per_page,
        after_created_at=after_created_at,
        after_id=after_id,
    )

    # Transform to Canvas JSON
    data = [page_view_to_canvas(row, tm) for row in rows]
    log.info("user=%d  returned=%d rows  bookmark=%s  hist_now=%s", user_id, len(data), "yes" if bookmark else "no", str(tm.historical_now())[:19])

    # Build pagination headers
    base_url = str(request.url).split("?")[0]
    params = {}
    if start_time:
        params["start_time"] = start_time
    if end_time:
        params["end_time"] = end_time
    params["per_page"] = str(per_page)

    headers = build_bookmark_link_header(base_url, params, rows, per_page)

    return JSONResponse(content=data, headers=headers)
