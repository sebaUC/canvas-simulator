import pytest


@pytest.mark.anyio
class TestDashboardStats:
    async def test_stats_no_auth_required_by_default(self, client) -> None:
        resp = await client.get("/dashboard/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert "simulation" in data
        assert "data" in data
        assert "api" in data
        assert "memory" in data

    async def test_stats_simulation_fields(self, client) -> None:
        resp = await client.get("/dashboard/stats")
        sim = resp.json()["simulation"]
        assert "status" in sim
        assert "simulation_now" in sim
        assert "historical_now" in sim
        assert "elapsed_days" in sim
        assert "semester_progress_pct" in sim

    async def test_stats_data_fields(self, client) -> None:
        resp = await client.get("/dashboard/stats")
        data = resp.json()["data"]
        assert "total_students" in data
        assert "total_page_views" in data
        assert "visible_page_views" in data
        assert "courses" in data


@pytest.mark.anyio
class TestDashboardReset:
    async def test_reset_returns_status(self, client) -> None:
        resp = await client.post("/dashboard/reset")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "reset"

    async def test_reset_changes_historical_now(self, client) -> None:
        # Get before
        resp1 = await client.get("/dashboard/stats")
        before = resp1.json()["simulation"]["historical_now"]

        # Reset
        await client.post("/dashboard/reset")

        # Get after
        resp2 = await client.get("/dashboard/stats")
        after = resp2.json()["simulation"]["historical_now"]

        # After reset, historical_now should be close to historical_start
        assert after != before


@pytest.mark.anyio
class TestDashboardSetTime:
    async def test_set_historical_now(self, client) -> None:
        resp = await client.post(
            "/dashboard/set-time",
            json={"historical_now": "2023-05-15T00:00:00Z"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "time_set"
        assert data["semester_progress_pct"] > 0

    async def test_set_time_invalid_body(self, client) -> None:
        resp = await client.post(
            "/dashboard/set-time",
            json={"foo": "bar"},
        )
        assert resp.status_code == 400


@pytest.mark.anyio
class TestDashboardHTML:
    async def test_serves_html(self, client) -> None:
        resp = await client.get("/dashboard")
        assert resp.status_code == 200
        assert "text/html" in resp.headers.get("content-type", "")
