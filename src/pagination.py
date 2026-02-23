import base64
import json
import math
from urllib.parse import urlencode


def encode_bookmark(created_at: str, row_id: str) -> str:
    """Encode a bookmark cursor from the last row's created_at and id."""
    payload = json.dumps({"created_at": created_at, "id": row_id})
    return base64.urlsafe_b64encode(payload.encode()).decode()


def decode_bookmark(bookmark: str) -> tuple[str, str]:
    """Decode a bookmark into (created_at, id). Raises ValueError if invalid."""
    try:
        payload = json.loads(base64.urlsafe_b64decode(bookmark))
        return payload["created_at"], payload["id"]
    except Exception as exc:
        raise ValueError(f"Invalid bookmark: {bookmark}") from exc


def build_bookmark_link_header(
    base_url: str,
    params: dict,
    rows: list[dict],
    per_page: int,
) -> dict[str, str]:
    """Build Link header for bookmark-based pagination (page_views style).

    Returns a dict of headers to add to the response.
    """
    headers: dict[str, str] = {}

    # Rate limit headers (Canvas always includes these)
    headers["X-Rate-Limit-Remaining"] = "500.0"
    headers["X-Request-Cost"] = "0.05"

    links = []
    # Current page link
    current_params = {k: v for k, v in params.items() if v is not None}
    current_url = f"{base_url}?{urlencode(current_params)}" if current_params else base_url
    links.append(f'<{current_url}>; rel="current"')

    # Next page link (if we got a full page, there might be more)
    if len(rows) >= per_page:
        last_row = rows[-1]
        bookmark = encode_bookmark(str(last_row["created_at"]), str(last_row["id"]))
        next_params = {**current_params, "bookmark": bookmark}
        next_params.pop("page", None)
        next_url = f"{base_url}?{urlencode(next_params)}"
        links.append(f'<{next_url}>; rel="next"')

    if links:
        headers["Link"] = ", ".join(links)

    return headers


def build_page_link_header(
    base_url: str,
    params: dict,
    page: int,
    per_page: int,
    total: int,
) -> dict[str, str]:
    """Build Link header for page-number pagination (enrollments/courses style)."""
    headers: dict[str, str] = {}
    headers["X-Rate-Limit-Remaining"] = "500.0"
    headers["X-Request-Cost"] = "0.05"

    total_pages = max(1, math.ceil(total / per_page))
    base_params = {k: v for k, v in params.items() if k not in ("page",) and v is not None}

    links = []

    # Current
    current_params = {**base_params, "page": page, "per_page": per_page}
    links.append(f'<{base_url}?{urlencode(current_params)}>; rel="current"')

    # Next
    if page < total_pages:
        next_params = {**base_params, "page": page + 1, "per_page": per_page}
        links.append(f'<{base_url}?{urlencode(next_params)}>; rel="next"')

    # Last
    last_params = {**base_params, "page": total_pages, "per_page": per_page}
    links.append(f'<{base_url}?{urlencode(last_params)}>; rel="last"')

    # First
    first_params = {**base_params, "page": 1, "per_page": per_page}
    links.append(f'<{base_url}?{urlencode(first_params)}>; rel="first"')

    if links:
        headers["Link"] = ", ".join(links)

    return headers
