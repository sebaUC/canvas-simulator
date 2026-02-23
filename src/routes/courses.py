import logging

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from ..auth import require_auth
from ..pagination import build_page_link_header
from ..transforms import course_to_canvas

log = logging.getLogger("api.courses")

router = APIRouter(prefix="/api/v1", dependencies=[require_auth])


@router.get("/accounts/{account_id}/courses")
def get_courses(
    request: Request,
    account_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    enrollment_term_id: int | None = Query(None),
    include: list[str] | None = Query(None, alias="include[]"),
) -> JSONResponse:
    """Canvas courses endpoint — page-number pagination."""
    db = request.app.state.db
    stats = request.app.state.stats

    stats.record_request("/api/v1/accounts/{id}/courses")

    rows, total = db.get_courses(page=page, per_page=per_page)

    data = [course_to_canvas(row) for row in rows]
    log.info("account=%d  returned=%d/%d  page=%d", account_id, len(data), total, page)

    base_url = str(request.url).split("?")[0]
    params = {}
    if enrollment_term_id:
        params["enrollment_term_id"] = str(enrollment_term_id)

    headers = build_page_link_header(base_url, params, page, per_page, total)

    return JSONResponse(content=data, headers=headers)
