import math

from .time_machine import TimeMachine

# Controller → asset_type mapping (Canvas convention)
CONTROLLER_TO_ASSET_TYPE: dict[str, str] = {
    "assignments": "Assignment",
    "files": "Attachment",
    "discussion_topics": "DiscussionTopic",
    "quizzes/quizzes": "Quizzes::Quiz",
    "wiki_pages": "WikiPage",
    "modules": "ContextModule",
    "announcements": "Announcement",
    "gradebooks": "Submission",
    "submissions": "Submission",
    "context_modules": "ContextModule",
    "conferences": "WebConference",
    "collaborations": "Collaboration",
    "pages": "WikiPage",
}


def _safe_float(value: object) -> float | None:
    """Convert to float, returning None for NaN/None."""
    if value is None:
        return None
    try:
        f = float(value)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def _safe_int(value: object) -> int | None:
    """Convert to int, returning None for NaN/None."""
    if value is None:
        return None
    try:
        f = float(value)
        if math.isnan(f):
            return None
        return int(f)
    except (TypeError, ValueError):
        return None


def _extract_links(links: object) -> dict[str, int | None]:
    """Extract links struct into Canvas API format."""
    if links is None:
        return {"user": None, "context": None, "asset": None, "account": None}

    if isinstance(links, dict):
        return {
            "user": _safe_int(links.get("user")),
            "context": _safe_int(links.get("context")),
            "asset": _safe_int(links.get("asset")),
            "account": _safe_int(links.get("account")),
        }

    # DuckDB struct comes as a dict-like or tuple
    try:
        return {
            "user": _safe_int(getattr(links, "user", None)),
            "context": _safe_int(getattr(links, "context", None)),
            "asset": _safe_int(getattr(links, "asset", None)),
            "account": _safe_int(getattr(links, "account", None)),
        }
    except Exception:
        return {"user": None, "context": None, "asset": None, "account": None}


def page_view_to_canvas(row: dict, tm: TimeMachine) -> dict:
    """Transform a parquet page_view row to Canvas API JSON format."""
    controller = row.get("controller", "") or ""
    asset_type = CONTROLLER_TO_ASSET_TYPE.get(controller)

    created_at = row.get("created_at")
    shifted_created_at = tm.shift_iso(str(created_at)) if created_at else None

    participated = row.get("participated")
    if isinstance(participated, str):
        participated = participated.lower() == "true"
    elif participated is None:
        participated = False

    http_method = row.get("http_method")
    if isinstance(http_method, str):
        http_method = http_method.upper()

    return {
        "id": str(row.get("id", "")),
        "url": row.get("url"),
        "context_type": row.get("context_type"),
        "controller": controller,
        "asset_type": asset_type,
        "action": row.get("action"),
        "interaction_seconds": _safe_float(row.get("interaction_seconds")),
        "created_at": shifted_created_at,
        "render_time": _safe_float(row.get("render_time")),
        "user_agent": row.get("user_agent"),
        "participated": bool(participated),
        "http_method": http_method,
        "remote_ip": row.get("remote_ip"),
        "contributed": False,
        "app_name": row.get("app_name"),
        "user_request": True,
        "links": _extract_links(row.get("links")),
    }


def enrollment_to_canvas(
    row: dict,
    *,
    course_id: int,
    include_grades: bool = False,
) -> dict:
    """Transform a grades.csv row to Canvas Enrollment JSON."""
    user_id = _safe_int(row.get("user_lms_id"))
    grade_raw = _safe_float(row.get("grade"))

    enrollment = {
        "id": f"{course_id}_{user_id}",
        "course_id": course_id,
        "user_id": user_id,
        "type": "StudentEnrollment",
        "enrollment_state": "active",
        "role": "StudentEnrollment",
        "user": {
            "id": user_id,
            "name": f"Student {user_id}",
            "sortable_name": f"{user_id}, Student",
        },
    }

    if include_grades and grade_raw is not None:
        # Chilean 1.0-7.0 → Canvas percentage 0-100
        # Formula: (grade - 1.0) / (7.0 - 1.0) * 100
        pct = max(0.0, min(100.0, (grade_raw - 1.0) / 6.0 * 100.0))
        enrollment["grades"] = {
            "current_score": round(pct, 2),
            "final_score": round(pct, 2),
            "current_grade": str(round(grade_raw, 1)),
            "final_grade": str(round(grade_raw, 1)),
        }

    return enrollment


def course_to_canvas(row: dict) -> dict:
    """Transform a course row to Canvas Course JSON."""
    return {
        "id": row.get("id"),
        "name": row.get("name", ""),
        "course_code": row.get("course_code", ""),
        "workflow_state": "available",
        "total_students": row.get("total_students", 0),
        "enrollment_term_id": 1,
    }


def student_summary_to_canvas(summary: dict, tm: TimeMachine) -> dict:
    """Transform a student activity summary to Canvas Analytics JSON."""
    return {
        "id": summary["id"],
        "page_views": summary["page_views"],
        "page_views_level": _activity_level(summary["page_views"]),
        "participations": summary["participations"],
        "participations_level": _activity_level(summary["participations"]),
        "tardiness_breakdown": {
            "missing": 0,
            "late": 0,
            "on_time": 0,
            "floating": 0,
            "total": 0,
        },
    }


def _activity_level(count: int) -> int:
    """Map activity count to Canvas level (0-3)."""
    if count == 0:
        return 0
    if count < 50:
        return 1
    if count < 500:
        return 2
    return 3
