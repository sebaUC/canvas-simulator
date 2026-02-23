from fastapi import APIRouter, Request

from ..auth import require_auth

router = APIRouter(prefix="/api/v1", dependencies=[require_auth])


@router.get("/users/self")
def get_self(request: Request) -> dict:
    """Canvas /api/v1/users/self — returns admin user profile."""
    return {
        "id": 1,
        "name": "Canvas Simulator Admin",
        "sortable_name": "Admin, Canvas Simulator",
        "short_name": "Simulator",
        "login_id": "admin@simulator.local",
        "locale": "es",
        "effective_locale": "es",
        "permissions": {
            "can_update_name": False,
            "can_update_avatar": False,
        },
    }
