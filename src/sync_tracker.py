from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Snapshot:
    id: int
    taken_at: datetime
    historical_now: datetime
    total_views: int
    total_participations: int
    active_students: int
    delta_views: int = 0
    delta_participations: int = 0
    delta_students: int = 0
    student_deltas: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "taken_at": self.taken_at.isoformat(),
            "historical_now": str(self.historical_now),
            "total_views": self.total_views,
            "total_participations": self.total_participations,
            "active_students": self.active_students,
            "delta_views": self.delta_views,
            "delta_participations": self.delta_participations,
            "delta_students": self.delta_students,
            "student_deltas": self.student_deltas,
        }


class SyncTracker:
    """Tracks activity snapshots to compute deltas between loads."""

    def __init__(self) -> None:
        self.snapshots: list[Snapshot] = []
        self._next_id = 1
        self._prev_student_map: dict[int, dict] = {}

    def take_snapshot(
        self,
        historical_now: datetime,
        student_activity: list[dict],
    ) -> Snapshot:
        # Build current map: {user_id: {page_views, participations}}
        current_map: dict[int, dict] = {}
        for row in student_activity:
            uid = row["user_id"]
            current_map[uid] = {
                "page_views": row["page_views"],
                "participations": row["participations"],
            }

        total_views = sum(r["page_views"] for r in current_map.values())
        total_parts = sum(r["participations"] for r in current_map.values())
        active = sum(1 for r in current_map.values() if r["page_views"] > 0)

        # Compute deltas against previous snapshot
        student_deltas: list[dict] = []
        if self._prev_student_map:
            for uid, curr in current_map.items():
                prev = self._prev_student_map.get(uid, {"page_views": 0, "participations": 0})
                dv = curr["page_views"] - prev["page_views"]
                dp = curr["participations"] - prev["participations"]
                if dv > 0 or dp > 0:
                    student_deltas.append({
                        "user_id": uid,
                        "delta_views": dv,
                        "delta_participations": dp,
                        "total_views": curr["page_views"],
                        "total_participations": curr["participations"],
                    })
            student_deltas.sort(key=lambda x: x["delta_views"], reverse=True)

            prev_total_views = sum(r["page_views"] for r in self._prev_student_map.values())
            prev_total_parts = sum(r["participations"] for r in self._prev_student_map.values())
            delta_views = total_views - prev_total_views
            delta_parts = total_parts - prev_total_parts
            delta_students = len(student_deltas)
        else:
            # First snapshot — everything is "new"
            delta_views = total_views
            delta_parts = total_parts
            delta_students = active
            for uid, curr in current_map.items():
                if curr["page_views"] > 0:
                    student_deltas.append({
                        "user_id": uid,
                        "delta_views": curr["page_views"],
                        "delta_participations": curr["participations"],
                        "total_views": curr["page_views"],
                        "total_participations": curr["participations"],
                    })
            student_deltas.sort(key=lambda x: x["delta_views"], reverse=True)

        snap = Snapshot(
            id=self._next_id,
            taken_at=datetime.now(timezone.utc),
            historical_now=historical_now,
            total_views=total_views,
            total_participations=total_parts,
            active_students=active,
            delta_views=delta_views,
            delta_participations=delta_parts,
            delta_students=delta_students,
            student_deltas=student_deltas,
        )

        self._prev_student_map = current_map
        self._next_id += 1
        self.snapshots.append(snap)
        return snap

    def get_snapshots(self, limit: int = 50) -> list[dict]:
        """Return snapshots newest-first."""
        return [s.to_dict() for s in reversed(self.snapshots[-limit:])]

    def get_latest(self) -> dict | None:
        if not self.snapshots:
            return None
        return self.snapshots[-1].to_dict()

    def reset(self) -> None:
        self.snapshots.clear()
        self._prev_student_map.clear()
        self._next_id = 1
