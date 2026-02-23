import pytest


@pytest.mark.anyio
class TestHealth:
    async def test_health_no_auth(self, client) -> None:
        resp = await client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "historical_now" in data
        assert "students" in data


@pytest.mark.anyio
class TestAuth:
    async def test_no_token_returns_401(self, client) -> None:
        resp = await client.get("/api/v1/users/self")
        assert resp.status_code == 401

    async def test_wrong_token_returns_401(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/self",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert resp.status_code == 401

    async def test_valid_token_returns_200(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/self",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == 1
        assert "name" in data


@pytest.mark.anyio
class TestPageViews:
    async def test_returns_page_views(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/100/page_views?per_page=10",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 3  # 3 test rows
        # Newest first
        assert data[0]["id"] == "pv-uuid-003"

    async def test_page_view_fields(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/100/page_views?per_page=1",
            headers={"Authorization": "Bearer dev-token"},
        )
        data = resp.json()
        pv = data[0]
        assert "id" in pv
        assert "url" in pv
        assert "created_at" in pv
        assert "links" in pv
        assert "user_request" in pv
        assert pv["user_request"] is True
        assert pv["contributed"] is False

    async def test_dates_are_shifted(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/100/page_views?per_page=1",
            headers={"Authorization": "Bearer dev-token"},
        )
        data = resp.json()
        # Original date was 2023, should be shifted
        created = data[0]["created_at"]
        assert "2023" not in created  # Should be shifted forward

    async def test_has_link_header(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/100/page_views?per_page=2",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert "Link" in resp.headers
        assert 'rel="current"' in resp.headers["Link"]
        # We requested per_page=2 and have 3 rows, so there should be a next
        assert 'rel="next"' in resp.headers["Link"]

    async def test_has_rate_limit_headers(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/100/page_views",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert resp.headers["X-Rate-Limit-Remaining"] == "500.0"
        assert resp.headers["X-Request-Cost"] == "0.05"

    async def test_nonexistent_student_returns_empty(self, client) -> None:
        resp = await client.get(
            "/api/v1/users/99999/page_views",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_bookmark_pagination(self, client) -> None:
        # First page: 2 rows
        resp1 = await client.get(
            "/api/v1/users/100/page_views?per_page=2",
            headers={"Authorization": "Bearer dev-token"},
        )
        data1 = resp1.json()
        assert len(data1) == 2

        # Extract bookmark from Link header
        link = resp1.headers["Link"]
        import re
        match = re.search(r'<([^>]+)>; rel="next"', link)
        assert match, "Should have next link"
        next_url = match.group(1)

        # Second page
        resp2 = await client.get(
            next_url,
            headers={"Authorization": "Bearer dev-token"},
        )
        data2 = resp2.json()
        assert len(data2) == 1  # Only 1 remaining
        assert data2[0]["id"] != data1[0]["id"]
        assert data2[0]["id"] != data1[1]["id"]


@pytest.mark.anyio
class TestEnrollments:
    async def test_returns_enrollments(self, client) -> None:
        resp = await client.get(
            "/api/v1/courses/200/enrollments",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 2
        assert data[0]["type"] == "StudentEnrollment"

    async def test_includes_grades(self, client) -> None:
        resp = await client.get(
            "/api/v1/courses/200/enrollments?include[]=grades",
            headers={"Authorization": "Bearer dev-token"},
        )
        data = resp.json()
        assert "grades" in data[0]
        assert "current_score" in data[0]["grades"]

    async def test_grade_conversion(self, client) -> None:
        resp = await client.get(
            "/api/v1/courses/200/enrollments?include[]=grades",
            headers={"Authorization": "Bearer dev-token"},
        )
        data = resp.json()
        # Student 100 has grade 5.5 → (5.5-1)/6*100 = 75.0
        student_100 = next(e for e in data if e["user_id"] == 100)
        assert student_100["grades"]["current_score"] == 75.0

    async def test_has_link_header(self, client) -> None:
        resp = await client.get(
            "/api/v1/courses/200/enrollments",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert "Link" in resp.headers


@pytest.mark.anyio
class TestCourses:
    async def test_returns_courses(self, client) -> None:
        resp = await client.get(
            "/api/v1/accounts/1/courses",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert data[0]["id"] == 200
        assert data[0]["workflow_state"] == "available"


@pytest.mark.anyio
class TestAnalytics:
    async def test_student_summaries(self, client) -> None:
        resp = await client.get(
            "/api/v1/courses/200/analytics/student_summaries",
            headers={"Authorization": "Bearer dev-token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 2  # 2 enrolled students

        # Student 100 should have page views
        s100 = next(s for s in data if s["id"] == 100)
        assert s100["page_views"] > 0
        assert "tardiness_breakdown" in s100

        # Student 101 has no parquet file → 0 views
        s101 = next(s for s in data if s["id"] == 101)
        assert s101["page_views"] == 0
