from datetime import datetime, timedelta, timezone


class TimeMachine:
    """Shifts historical dates to simulated present time.

    Starts PAUSED. Call start() to begin. historical_now() only advances
    while running. When paused, it returns the frozen historical time.
    """

    def __init__(
        self,
        historical_start: datetime,
        historical_end: datetime,
        simulation_start: datetime,
    ) -> None:
        self.historical_start = historical_start
        self.historical_end = historical_end
        self._original_simulation_start = simulation_start
        self.simulation_start = simulation_start

        # Start paused — nothing is visible until user clicks Start
        self._paused = True
        self._frozen_historical: datetime = historical_start

    @property
    def status(self) -> str:
        if self._paused:
            return "paused"
        return "running"

    @property
    def offset(self) -> timedelta:
        return self.simulation_start - self.historical_start

    @property
    def semester_duration(self) -> timedelta:
        return self.historical_end - self.historical_start

    def simulation_now(self) -> datetime:
        return datetime.now(timezone.utc)

    def historical_now(self) -> datetime:
        """Current moment mapped back to historical time.

        When paused, returns the frozen value. When running, advances in real time.
        """
        if self._paused:
            return self._frozen_historical

        now = datetime.now(timezone.utc)
        historical = now - self.offset
        return min(historical, self.historical_end)

    def to_historical(self, sim_dt: datetime) -> datetime:
        """Convert a simulation datetime to historical datetime."""
        return sim_dt - self.offset

    def to_simulation(self, hist_dt: datetime) -> datetime:
        """Convert a historical datetime to simulation datetime."""
        return hist_dt + self.offset

    def shift_iso(self, hist_iso: str) -> str:
        """Shift an ISO timestamp string from historical to simulation time."""
        hist_dt = datetime.fromisoformat(hist_iso.replace("Z", "+00:00"))
        sim_dt = self.to_simulation(hist_dt)
        return sim_dt.strftime("%Y-%m-%dT%H:%M:%S%z")

    def elapsed_days(self) -> float:
        """Days elapsed in historical time since semester start."""
        elapsed = (self.historical_now() - self.historical_start).total_seconds()
        return max(0.0, elapsed / 86400)

    def semester_progress_pct(self) -> float:
        """Percentage through the semester (0-100)."""
        elapsed = (self.historical_now() - self.historical_start).total_seconds()
        total = self.semester_duration.total_seconds()
        if total <= 0:
            return 0.0
        return min(100.0, max(0.0, (elapsed / total) * 100))

    def start(self) -> None:
        """Start or resume the simulation. Time begins advancing."""
        if not self._paused:
            return
        # Set simulation_start so that historical_now() continues from frozen point
        now = datetime.now(timezone.utc)
        self.simulation_start = now - self._frozen_historical + self.historical_start
        self._paused = False

    def pause(self) -> None:
        """Pause the simulation. Freezes historical_now() at current value."""
        if self._paused:
            return
        self._frozen_historical = self.historical_now()
        self._paused = True

    def reset(self) -> None:
        """Reset simulation to t=0 and pause."""
        self._frozen_historical = self.historical_start
        self._paused = True

    def set_historical_now(self, target_historical: datetime) -> None:
        """Jump simulation to a specific historical time."""
        target_historical = min(target_historical, self.historical_end)
        target_historical = max(target_historical, self.historical_start)

        if self._paused:
            self._frozen_historical = target_historical
        else:
            # Adjust simulation_start so running clock matches target
            now = datetime.now(timezone.utc)
            self.simulation_start = now - target_historical + self.historical_start
