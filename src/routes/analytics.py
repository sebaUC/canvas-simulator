import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..auth import require_auth
from ..transforms import student_summary_to_canvas

log = logging.getLogger("api.analytics")

router = APIRouter(prefix="/api/v1", dependencies=[require_auth])


@router.get("/courses/{course_id}/analytics/student_summaries")
def get_student_summaries(
    request: Request,
    course_id: int,
) -> JSONResponse:
    """Canvas analytics student_summaries — aggregated per student."""
    tm = request.app.state.time_machine
    db = request.app.state.db
    stats = request.app.state.stats

    stats.record_request("/api/v1/courses/{id}/analytics/student_summaries")

    summaries = db.get_student_summaries(course_id, before=tm.historical_now())

    data = [student_summary_to_canvas(s, tm) for s in summaries]
    log.info("course=%d  students=%d  hist_now=%s", course_id, len(data), str(tm.historical_now())[:19])

    headers = {
        "X-Rate-Limit-Remaining": "500.0",
        "X-Request-Cost": "0.05",
    }

    return JSONResponse(content=data, headers=headers)
