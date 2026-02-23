from datetime import datetime, timedelta, timezone

from src.time_machine import TimeMachine


def _make_tm(
    hist_start: str = "2023-03-01T00:00:00+00:00",
    hist_end: str = "2023-07-31T23:59:59+00:00",
    sim_start: str = "2026-03-01T00:00:00+00:00",
) -> TimeMachine:
    return TimeMachine(
        historical_start=datetime.fromisoformat(hist_start),
        historical_end=datetime.fromisoformat(hist_end),
        simulation_start=datetime.fromisoformat(sim_start),
    )


class TestOffset:
    def test_offset_is_3_years(self) -> None:
        tm = _make_tm()
        # 2026-03-01 - 2023-03-01 = 1096 days (3 years, one leap year)
        assert tm.offset == timedelta(days=1096)

    def test_offset_changes_after_reset(self) -> None:
        tm = _make_tm()
        original = tm.offset
        tm.reset()
        # After reset, simulation_start is now(), offset will be different
        assert tm.offset != original


class TestConversion:
    def test_to_historical_roundtrip(self) -> None:
        tm = _make_tm()
        sim_dt = datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc)
        hist_dt = tm.to_historical(sim_dt)
        assert hist_dt == datetime(2023, 4, 15, 12, 0, tzinfo=timezone.utc)
        assert tm.to_simulation(hist_dt) == sim_dt

    def test_shift_iso(self) -> None:
        tm = _make_tm()
        result = tm.shift_iso("2023-03-15T10:30:00+00:00")
        assert "2026-03-15" in result
        assert "10:30:00" in result


class TestHistoricalNow:
    def test_capped_at_end(self) -> None:
        # If simulation has been running long enough, historical_now caps at end
        tm = _make_tm(sim_start="2020-01-01T00:00:00+00:00")
        hist_now = tm.historical_now()
        assert hist_now <= tm.historical_end

    def test_before_start_gives_early_date(self) -> None:
        # Simulation just started moments ago
        tm = TimeMachine(
            historical_start=datetime(2023, 3, 1, tzinfo=timezone.utc),
            historical_end=datetime(2023, 7, 31, 23, 59, 59, tzinfo=timezone.utc),
            simulation_start=datetime.now(timezone.utc),
        )
        hist_now = tm.historical_now()
        # Should be very close to historical_start
        delta = abs((hist_now - tm.historical_start).total_seconds())
        assert delta < 5  # within 5 seconds


class TestSemesterProgress:
    def test_zero_at_start(self) -> None:
        tm = TimeMachine(
            historical_start=datetime(2023, 3, 1, tzinfo=timezone.utc),
            historical_end=datetime(2023, 7, 31, 23, 59, 59, tzinfo=timezone.utc),
            simulation_start=datetime.now(timezone.utc),
        )
        pct = tm.semester_progress_pct()
        assert pct < 1.0

    def test_hundred_at_end(self) -> None:
        tm = _make_tm(sim_start="2020-01-01T00:00:00+00:00")
        pct = tm.semester_progress_pct()
        assert pct == 100.0


class TestReset:
    def test_reset_moves_start_to_now(self) -> None:
        tm = _make_tm()
        before = datetime.now(timezone.utc)
        tm.reset()
        after = datetime.now(timezone.utc)
        assert before <= tm.simulation_start <= after

    def test_elapsed_near_zero_after_reset(self) -> None:
        tm = _make_tm()
        tm.reset()
        assert tm.elapsed_days() < 0.01


class TestSetHistoricalNow:
    def test_set_to_mid_semester(self) -> None:
        tm = _make_tm()
        mid = datetime(2023, 5, 15, tzinfo=timezone.utc)
        tm.set_historical_now(mid)
        actual = tm.historical_now()
        # Should be very close to the target
        delta = abs((actual - mid).total_seconds())
        assert delta < 2
