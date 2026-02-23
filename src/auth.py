from fastapi import Depends, HTTPException, Request

from .config import settings


def verify_token(request: Request) -> str:
    """Validate Bearer token from Authorization header. Returns the token."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail={"errors": [{"message": "Invalid access token."}]},
        )

    token = auth_header[7:]  # Strip "Bearer "
    if token != settings.canvas_api_token:
        raise HTTPException(
            status_code=401,
            detail={"errors": [{"message": "Invalid access token."}]},
        )

    return token


def verify_dashboard_token(request: Request) -> None:
    """Optional dashboard auth. No-op if DASHBOARD_TOKEN is empty."""
    if not settings.dashboard_token:
        return

    token = request.query_params.get("token", "")
    if token != settings.dashboard_token:
        raise HTTPException(status_code=403, detail="Invalid dashboard token")


# FastAPI dependency
require_auth = Depends(verify_token)
require_dashboard = Depends(verify_dashboard_token)
