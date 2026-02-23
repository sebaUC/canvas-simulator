import logging

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from ..auth import require_auth
from ..pagination import build_page_link_header
from ..transforms import enrollment_to_canvas

log = logging.getLogger("api.enrollments")

router = APIRouter(prefix="/api/v1", dependencies=[require_auth])


@router.get("/courses/{course_id}/enrollments")
def get_enrollments(
    request: Request,
    course_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    type: list[str] | None = Query(None, alias="type[]"),
    include: list[str] | None = Query(None, alias="include[]"),
) -> JSONResponse:
    """Canvas enrollments endpoint — page-number pagination."""
    db = request.app.state.db
    stats = request.app.state.stats

    stats.record_request("/api/v1/courses/{id}/enrollments")

    include_grades = include is not None and "grades" in include

    rows, total = db.get_enrollments(
        course_id,
        page=page,
        per_page=per_page,
    )

    data = [
        enrollment_to_canvas(row, course_id=course_id, include_grades=include_grades)
        for row in rows
    ]
    log.info("course=%d  returned=%d/%d  page=%d  grades=%s", course_id, len(data), total, page, include_grades)

    base_url = str(request.url).split("?")[0]
    params = {}
    if type:
        params["type[]"] = ",".join(type)
    if include:
        params["include[]"] = ",".join(include)

    headers = build_page_link_header(base_url, params, page, per_page, total)

    return JSONResponse(content=data, headers=headers)
